import uuid
from pathlib import Path
from django.conf import settings
from django.db import models
from django.core.validators import MinValueValidator
from decimal import Decimal
from django.utils import timezone

POSITIVE = MinValueValidator(Decimal("0.01"))
TYPE = [("income","Income"),("expense","Expense")]
PAYMENT = [(x,x) for x in ["UPI","Cash","Debit Card","Credit Card","Bank Transfer","Other"]]
CURRENCIES = [(x,x) for x in ["INR","USD","EUR","GBP"]]

# Historical migration 0001 references this callable; no active upload model uses it.
def receipt_path(instance, filename):
    return f"{instance.user_id}/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"

class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name="profile")
    currency = models.CharField(max_length=3,choices=CURRENCIES,default="INR")

class Category(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    name = models.CharField(max_length=60)
    type = models.CharField(max_length=7,choices=TYPE)
    color = models.CharField(max_length=7,default="#687cf5")
    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["user","name","type"],name="unique_category")]

class Account(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    name = models.CharField(max_length=60)
    type = models.CharField(max_length=20,choices=[(x,x) for x in ["Bank","Cash","Wallet","Credit Card"]],default="Bank")
    opening_balance = models.DecimalField(max_digits=14,decimal_places=2,default=0)
    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["user","name"],name="unique_account")]

class Transaction(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    title = models.CharField(max_length=120)
    payee = models.CharField(max_length=150,blank=True,default="")
    type = models.CharField(max_length=7,choices=TYPE)
    amount = models.DecimalField(max_digits=14,decimal_places=2,validators=[POSITIVE])
    category = models.ForeignKey(Category,on_delete=models.PROTECT)
    account = models.ForeignKey(Account,on_delete=models.PROTECT)
    date = models.DateField(default=timezone.localdate)
    payment_method = models.CharField(max_length=20,choices=PAYMENT,default="UPI")
    description = models.TextField(blank=True,max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)
    import_key = models.CharField(max_length=64,blank=True,default="",editable=False)
    class Meta:
        ordering = ["-date","-id"]
        indexes = [models.Index(fields=["user","date"]), models.Index(fields=["user","type","date"])]
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0),name="positive_transaction_amount"),models.UniqueConstraint(fields=["user","import_key"],condition=~models.Q(import_key=""),name="unique_import_key")]

# Historical migration 0002 references this callable; migration 0003 removes the table.
def attachment_path(instance, filename):
    return f"{instance.transaction.user_id}/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"

class Budget(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    category = models.ForeignKey(Category,on_delete=models.PROTECT,null=True,blank=True)
    month = models.DateField()
    limit = models.DecimalField(max_digits=14,decimal_places=2,validators=[POSITIVE])
    class Meta:
        ordering = ["-month","category__name"]
        constraints = [models.UniqueConstraint(fields=["user","category","month"],name="unique_category_budget"),models.UniqueConstraint(fields=["user","month"],condition=models.Q(category__isnull=True),name="unique_total_budget"),models.CheckConstraint(condition=models.Q(limit__gt=0),name="positive_budget")]

class BudgetAlert(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    budget = models.ForeignKey(Budget,on_delete=models.CASCADE)
    threshold = models.PositiveSmallIntegerField()
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["budget","threshold"],name="unique_budget_alert")]
        ordering=["-created_at"]
