import re
from django.contrib.auth import get_user_model, password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Sum, Q
from django.utils import timezone
from rest_framework import serializers
from .models import Account, Category, Transaction, Budget, Profile, BudgetAlert
from .services import budget_status
User = get_user_model()

class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=150)
    name = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True,trim_whitespace=False)
    def validate_email(self,value):
        value=value.strip().lower()
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value
    def validate(self,attrs):
        candidate=User(username=attrs["email"],email=attrs["email"],first_name=attrs["name"])
        try: password_validation.validate_password(attrs["password"],candidate)
        except DjangoValidationError as e: raise serializers.ValidationError({"password":e.messages})
        return attrs
    def create(self,data):
        from .services import create_defaults
        from django.db import transaction
        with transaction.atomic():
            user=User.objects.create_user(username=data["email"],email=data["email"],first_name=data["name"],password=data["password"])
            create_defaults(user)
        return user

class ProfileSerializer(serializers.ModelSerializer):
    name=serializers.CharField(source="user.first_name",max_length=150)
    email=serializers.EmailField(source="user.email",read_only=True)
    class Meta:
        model=Profile
        fields=["name","email","currency"]
    def update(self,instance,validated_data):
        user_data=validated_data.pop("user",{})
        if "first_name" in user_data:
            instance.user.first_name=user_data["first_name"]
            instance.user.save(update_fields=["first_name"])
        return super().update(instance,validated_data)

class OwnedSerializer(serializers.ModelSerializer):
    @property
    def user(self): return self.context["request"].user
    def check_owner(self,obj,field):
        if obj is not None and obj.user_id!=self.user.pk:
            raise serializers.ValidationError({field:"Invalid selection."})
    def unique(self,model,**fields):
        qs=model.objects.filter(user=self.user,**fields)
        if self.instance: qs=qs.exclude(pk=self.instance.pk)
        if qs.exists(): raise serializers.ValidationError("A matching record already exists.")
    def current(self,attrs,key):
        return attrs.get(key,getattr(self.instance,key,None))

class CategorySerializer(OwnedSerializer):
    class Meta:
        model=Category
        fields=["id","name","type","color"]
    def validate_color(self,value):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}",value):
            raise serializers.ValidationError("Use a six-digit hex color.")
        return value
    def validate(self,attrs):
        self.unique(Category,name=self.current(attrs,"name"),type=self.current(attrs,"type"))
        if self.instance and attrs.get("type",self.instance.type)!=self.instance.type:
            if self.instance.transaction_set.exists() or self.instance.budget_set.exists():
                raise serializers.ValidationError("Cannot change the type of a category in use.")
        return attrs

class AccountSerializer(OwnedSerializer):
    balance=serializers.SerializerMethodField()
    class Meta:
        model=Account
        fields=["id","name","type","opening_balance","balance"]
    def get_balance(self,obj) -> str:
        totals=obj.transaction_set.aggregate(income=Sum("amount",filter=Q(type="income")),expense=Sum("amount",filter=Q(type="expense")))
        return str(obj.opening_balance+(totals["income"] or 0)-(totals["expense"] or 0))
    def validate(self,attrs):
        self.unique(Account,name__iexact=self.current(attrs,"name"))
        return attrs

class TransactionSerializer(OwnedSerializer):
    category_name=serializers.CharField(source="category.name",read_only=True)
    category_color=serializers.CharField(source="category.color",read_only=True)
    account_name=serializers.CharField(source="account.name",read_only=True)
    account=serializers.PrimaryKeyRelatedField(queryset=Account.objects.all(),required=False)
    new_account_name=serializers.CharField(max_length=60,required=False,allow_blank=False,write_only=True)
    new_account_type=serializers.ChoiceField(choices=[("Bank","Bank"),("Cash","Cash"),("Wallet","Wallet"),("Credit Card","Credit Card")],required=False,write_only=True)
    class Meta:
        model=Transaction
        fields=["id","title","payee","type","amount","category","category_name","category_color","account","account_name","new_account_name","new_account_type","date","payment_method","description","created_at"]
        read_only_fields=["created_at"]
    def to_internal_value(self,data):
        if isinstance(data,dict):
            unknown=set(data)-set(self.fields)
            if unknown:
                raise serializers.ValidationError({field:"Unknown transaction field." for field in sorted(unknown)})
        return super().to_internal_value(data)
    def validate(self,attrs):
        new_name=attrs.pop("new_account_name",None)
        new_type=attrs.pop("new_account_type",None)
        if new_type and not new_name:
            raise serializers.ValidationError({"new_account_type":"Provide an account name."})
        if new_name:
            new_name=" ".join(new_name.split())
            if not new_name or any(ord(char)<32 for char in new_name):
                raise serializers.ValidationError({"new_account_name":"Enter a readable account name."})
            if attrs.get("account") is not None:
                raise serializers.ValidationError({"account":"Select an existing account or enter a new account name, not both."})
            # Only assign the account in create/update so invalid transactions never create accounts.
            self._new_account=(new_name,new_type or "Bank")
        else:
            self._new_account=None
        if not self._new_account and not self.current(attrs,"account"):
            raise serializers.ValidationError({"account":"Select an account or enter a new account name."})
        cat=self.current(attrs,"category"); account=self.current(attrs,"account")
        if self._new_account: account=None
        self.check_owner(cat,"category"); self.check_owner(account,"account")
        if cat and cat.type!=self.current(attrs,"type"):
            raise serializers.ValidationError({"category":"Category must match transaction type."})
        if self.current(attrs,"date") and self.current(attrs,"date")>timezone.localdate():
            raise serializers.ValidationError({"date":"Transaction date cannot be in the future."})
        return attrs
    def assign_account(self,attrs):
        if self._new_account:
            # Serialized with the transaction under the view's atomic block. Reuse account names,
            # case-insensitively; never silently replace the account's type or opening balance.
            from django.db import transaction
            name,kind=self._new_account
            with transaction.atomic():
                User.objects.select_for_update().get(pk=self.user.pk)
                matches=list(Account.objects.filter(user=self.user,name__iexact=name)[:2])
                if len(matches)>1:
                    raise serializers.ValidationError({"new_account_name":"Multiple saved accounts have this name. Choose a specific saved account."})
                attrs["account"]=matches[0] if matches else Account.objects.create(user=self.user,name=name,type=kind)
    def create(self,validated_data):
        self.assign_account(validated_data)
        return super().create(validated_data)
    def update(self,instance,validated_data):
        self.assign_account(validated_data)
        return super().update(instance,validated_data)

class BudgetSerializer(OwnedSerializer):
    category_name=serializers.SerializerMethodField()
    spent=serializers.SerializerMethodField()
    remaining=serializers.SerializerMethodField()
    utilization=serializers.SerializerMethodField()
    class Meta:
        model=Budget
        fields=["id","category","category_name","month","limit","spent","remaining","utilization"]
        validators=[]
    def get_category_name(self,obj) -> str: return obj.category.name if obj.category else "Overall budget"
    def get_spent(self,obj) -> str: return str(budget_status(obj)["spent"])
    def get_remaining(self,obj) -> str: return str(budget_status(obj)["remaining"])
    def get_utilization(self,obj) -> float: return budget_status(obj)["utilization"]
    def validate(self,attrs):
        cat=self.current(attrs,"category"); self.check_owner(cat,"category")
        if cat and cat.type!="expense": raise serializers.ValidationError({"category":"Select an expense category."})
        month=self.current(attrs,"month")
        if month.day!=1: raise serializers.ValidationError({"month":"Use the first day of the month."})
        self.unique(Budget,category=cat,month=month)
        return attrs

class AlertSerializer(serializers.ModelSerializer):
    message=serializers.SerializerMethodField()
    class Meta:
        model=BudgetAlert
        fields=["id","message","read","created_at","threshold"]
        read_only_fields=["message","created_at","threshold"]
    def get_message(self,obj) -> str:
        name=obj.budget.category.name if obj.budget.category else "Overall budget"
        return f"{name} reached {obj.threshold}% of its {obj.budget.month:%B %Y} limit."

class RefreshInput(serializers.Serializer):
    refresh=serializers.CharField()
class ResetInput(serializers.Serializer):
    email=serializers.EmailField()
class ResetConfirmInput(serializers.Serializer):
    uid=serializers.CharField()
    token=serializers.CharField()
    password=serializers.CharField(write_only=True)
class UploadInput(serializers.Serializer):
    file=serializers.FileField()
class ImportResult(serializers.Serializer):
    imported=serializers.IntegerField()
    skipped=serializers.IntegerField()
class MessageSerializer(serializers.Serializer):
    detail=serializers.CharField()
class AnalyticsResult(serializers.Serializer):
    summary=serializers.DictField()
    previous=serializers.DictField()
    previous_range=serializers.DictField()
    categories=serializers.ListField(child=serializers.DictField())
    methods=serializers.ListField(child=serializers.DictField())
    trends=serializers.ListField(child=serializers.DictField())
    insights=serializers.ListField(child=serializers.CharField())

class PasswordChangeInput(serializers.Serializer):
    current_password=serializers.CharField(write_only=True,trim_whitespace=False,max_length=256)
    new_password=serializers.CharField(write_only=True,trim_whitespace=False,max_length=256)
    confirm_password=serializers.CharField(write_only=True,trim_whitespace=False,max_length=256)
    def validate(self,attrs):
        user=self.context["request"].user
        if not user.check_password(attrs["current_password"]):
            raise serializers.ValidationError({"current_password":"Current password is incorrect."})
        if attrs["new_password"]!=attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password":"Passwords do not match."})
        if attrs["current_password"]==attrs["new_password"]:
            raise serializers.ValidationError({"new_password":"Choose a different password."})
        try: password_validation.validate_password(attrs["new_password"],user)
        except DjangoValidationError as e: raise serializers.ValidationError({"new_password":e.messages})
        return attrs
