import csv, hashlib, io, json, logging
from datetime import date
from django.conf import settings
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction, IntegrityError
from django.db.models import Q, ProtectedError
from django.http import HttpResponse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils import timezone
from rest_framework import filters, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from .models import Account, Category, Transaction, Budget, Profile, BudgetAlert
from .serializers import RegisterSerializer, ProfileSerializer, AccountSerializer, CategorySerializer, TransactionSerializer, BudgetSerializer, AlertSerializer
from .services import analytics, date_range, update_budget_alerts, totals
from .serializers import RefreshInput, ResetInput, ResetConfirmInput, UploadInput, ImportResult, MessageSerializer, AnalyticsResult, PasswordChangeInput

User=get_user_model()
log=logging.getLogger(__name__)

class LoginView(TokenObtainPairView):
    throttle_classes=[ScopedRateThrottle]; throttle_scope="auth"

class RefreshView(TokenRefreshView):
    throttle_classes=[ScopedRateThrottle]; throttle_scope="auth"

class PublicAuth(APIView):
    permission_classes=[AllowAny]
    throttle_classes=[ScopedRateThrottle]
    throttle_scope="auth"

class RegisterView(PublicAuth):
    @extend_schema(request=RegisterSerializer,responses={201:ProfileSerializer})
    def post(self,request):
        s=RegisterSerializer(data=request.data); s.is_valid(raise_exception=True)
        try: user=s.save()
        except IntegrityError: raise ValidationError({"email":"An account already exists."})
        return Response(ProfileSerializer(user.profile).data,status=201)

class LogoutView(APIView):
    @extend_schema(request=RefreshInput,responses={204:None})
    def post(self,request):
        try:
            token=RefreshToken(request.data.get("refresh",""))
            if str(token["user_id"])!=str(request.user.pk): raise TokenError("Invalid token")
            token.blacklist()
        except (TokenError,KeyError): raise ValidationError("Invalid refresh token.")
        return Response(status=204)

class ProfileView(APIView):
    @extend_schema(responses=ProfileSerializer)
    def get(self,request):
        obj,_=Profile.objects.get_or_create(user=request.user)
        return Response(ProfileSerializer(obj).data)
    @extend_schema(request=ProfileSerializer,responses=ProfileSerializer)
    def patch(self,request):
        obj,_=Profile.objects.get_or_create(user=request.user)
        s=ProfileSerializer(obj,data=request.data,partial=True); s.is_valid(raise_exception=True); s.save()
        return Response(s.data)

class PasswordChangeView(APIView):
    throttle_classes=[ScopedRateThrottle]; throttle_scope="auth"
    @extend_schema(request=PasswordChangeInput,responses=MessageSerializer)
    def post(self,request):
        s=PasswordChangeInput(data=request.data,context={"request":request}); s.is_valid(raise_exception=True)
        with transaction.atomic():
            user=request.user
            user.set_password(s.validated_data["new_password"]); user.save(update_fields=["password"])
            from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
            for token in OutstandingToken.objects.filter(user=user): BlacklistedToken.objects.get_or_create(token=token)
        return Response({"detail":"Password changed. Sign in again with your new password."})

class PasswordResetView(PublicAuth):
    @extend_schema(request=ResetInput,responses=MessageSerializer)
    def post(self,request):
        email=str(request.data.get("email","")).strip().lower()
        user=User.objects.filter(username=email,is_active=True).first()
        if user:
            uid=urlsafe_base64_encode(force_bytes(user.pk))
            token=default_token_generator.make_token(user)
            url=f"{settings.FRONTEND_URL}/?reset={uid}&token={token}"
            try: send_mail("Reset your Pennywise password",f"Use this link to reset your password: {url}",settings.DEFAULT_FROM_EMAIL,[user.email])
            except Exception: log.exception("Password reset email failed")
        return Response({"detail":"If the account exists, a password reset link has been sent."})

class PasswordResetConfirmView(PublicAuth):
    @extend_schema(request=ResetConfirmInput,responses=MessageSerializer)
    def post(self,request):
        try: user=User.objects.get(pk=urlsafe_base64_decode(str(request.data.get("uid",""))).decode())
        except (User.DoesNotExist,ValueError,TypeError,OverflowError): raise ValidationError("Invalid or expired reset link.")
        if not default_token_generator.check_token(user,str(request.data.get("token",""))): raise ValidationError("Invalid or expired reset link.")
        pwd=request.data.get("password","")
        if not isinstance(pwd,str): raise ValidationError("Password must be text.")
        try: password_validation.validate_password(pwd,user)
        except DjangoValidationError as e: raise ValidationError({"password":e.messages})
        with transaction.atomic():
            user.set_password(pwd); user.save(update_fields=["password"])
            from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
            for token in OutstandingToken.objects.filter(user=user): BlacklistedToken.objects.get_or_create(token=token)
        return Response({"detail":"Password updated."})

class OwnedViewSet(viewsets.ModelViewSet):
    def get_queryset(self):
        return self.queryset.filter(user=self.request.user) if self.request.user.is_authenticated else self.queryset.none()
    def perform_create(self,s):
        try: s.save(user=self.request.user)
        except IntegrityError: raise ValidationError("Record already exists or is invalid.")
    def perform_update(self,s):
        try: s.save()
        except IntegrityError: raise ValidationError("Record already exists or is invalid.")
    def perform_destroy(self,instance):
        try: instance.delete()
        except ProtectedError: raise ValidationError("This record is in use. Remove related transactions or budgets first.")

class CategoryViewSet(OwnedViewSet):
    queryset=Category.objects.all(); serializer_class=CategorySerializer; pagination_class=None

class AccountViewSet(OwnedViewSet):
    queryset=Account.objects.all(); serializer_class=AccountSerializer; pagination_class=None

class BudgetViewSet(OwnedViewSet):
    queryset=Budget.objects.select_related("category"); serializer_class=BudgetSerializer; pagination_class=None
    def get_queryset(self):
        qs=super().get_queryset()
        if self.request.query_params.get("month"):
            try: month=date.fromisoformat(self.request.query_params["month"])
            except ValueError: raise ValidationError("Invalid month.")
            qs=qs.filter(month=month.replace(day=1))
        return qs
    def perform_create(self,s):
        super().perform_create(s); update_budget_alerts(self.request.user,[s.instance.month])
    def perform_update(self,s):
        super().perform_update(s); update_budget_alerts(self.request.user,[s.instance.month])

def transaction_filters(qs,params):
    for key in ["type","payment_method"]:
        if params.get(key): qs=qs.filter(**{key:params[key]})
    for key in ["category","account"]:
        if params.get(key):
            try: qs=qs.filter(**{key+"_id":int(params[key])})
            except ValueError: raise ValidationError(f"Invalid {key}.")
    for key,lookup in [("start","date__gte"),("end","date__lte")]:
        if params.get(key):
            try: qs=qs.filter(**{lookup:date.fromisoformat(params[key])})
            except ValueError: raise ValidationError(f"Invalid {key} date.")
    from decimal import Decimal, InvalidOperation
    for key,lookup in [("min_amount","amount__gte"),("max_amount","amount__lte")]:
        if params.get(key):
            try:
                amount=Decimal(params[key])
                if not amount.is_finite(): raise InvalidOperation()
                qs=qs.filter(**{lookup:amount})
            except (InvalidOperation,ValueError): raise ValidationError(f"Invalid {key}.")
    if params.get("search"): qs=qs.filter(Q(account__name__icontains=params["search"])|Q(payee__icontains=params["search"])|Q(title__icontains=params["search"])|Q(description__icontains=params["search"])|Q(category__name__icontains=params["search"]))
    return qs

class TransactionViewSet(OwnedViewSet):
    queryset=Transaction.objects.select_related("category","account")
    serializer_class=TransactionSerializer
    parser_classes=[JSONParser]
    filter_backends=[filters.OrderingFilter]
    ordering_fields=["date","amount","title","created_at"]
    ordering=["-date","-id"]
    def get_queryset(self): return transaction_filters(super().get_queryset(),self.request.query_params)
    def perform_create(self,s):
        with transaction.atomic():
            super().perform_create(s); update_budget_alerts(self.request.user,[s.instance.date])
    def perform_update(self,s):
        old_date=s.instance.date
        with transaction.atomic():
            super().perform_update(s); update_budget_alerts(self.request.user,[old_date,s.instance.date])
    def perform_destroy(self,obj):
        super().perform_destroy(obj)
class AnalyticsView(APIView):
    @extend_schema(parameters=[OpenApiParameter("start",OpenApiTypes.DATE),OpenApiParameter("end",OpenApiTypes.DATE),OpenApiParameter("group",str,enum=["day","week","month","year"])],responses=AnalyticsResult)
    def get(self,request):
        try: start,end=date_range(request.query_params)
        except ValueError as e: raise ValidationError(str(e))
        group=request.query_params.get("group","day")
        if group not in ("day","week","month","year"): raise ValidationError("Invalid grouping.")
        return Response(analytics(request.user,start,end,group))

class AlertViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class=AlertSerializer; queryset=BudgetAlert.objects.select_related("budget__category")
    pagination_class=None
    def get_queryset(self):
        return self.queryset.filter(user=self.request.user) if self.request.user.is_authenticated else self.queryset.none()
    @action(detail=True,methods=["post"])
    def mark_read(self,request,pk=None):
        obj=self.get_object(); obj.read=True; obj.save(update_fields=["read"])
        return Response(self.get_serializer(obj).data)
    @action(detail=False,methods=["post"])
    def read_all(self,request):
        self.get_queryset().update(read=True)
        return Response(status=204)

class ImportView(APIView):
    """Import normalized bank transactions with all-or-nothing validation."""
    @extend_schema(request={"multipart/form-data":UploadInput},responses=ImportResult)
    def post(self,request):
        file=request.FILES.get("file")
        if not file or file.size>2*1024*1024 or not file.name.lower().endswith(".csv"):
            raise ValidationError("Upload a CSV file up to 2 MB.")
        try:
            reader=csv.DictReader(io.StringIO(file.read().decode("utf-8-sig")))
            headers=reader.fieldnames or []
            if not {"date","title","category","account","payment_method"}.issubset(headers) or not ({"type","amount"}.issubset(headers) or {"debit","credit"}.issubset(headers)):
                raise ValidationError("Columns must include date,title,category,account,payment_method and either type,amount or debit,credit.")
            raw=[]
            for row in reader:
                raw.append(row)
                if len(raw)>2000: raise ValidationError("At most 2000 rows per import.")
        except (UnicodeDecodeError,csv.Error): raise ValidationError("Invalid UTF-8 CSV.")
        from decimal import Decimal, InvalidOperation
        cat={(c.type,c.name.casefold()):c for c in Category.objects.filter(user=request.user)}
        accounts={a.name.casefold():a for a in Account.objects.filter(user=request.user)}
        invalid=[]; valid=[]
        for i,row in enumerate(raw,2):
            try:
                row={k:(v or "").strip() for k,v in row.items() if k is not None}
                if "type" in headers and "amount" in headers: kind=row["type"].lower(); amount=row["amount"]
                else:
                    debit=Decimal(row.get("debit") or "0"); credit=Decimal(row.get("credit") or "0")
                    if debit>0 and credit==0: kind="expense"; amount=str(debit)
                    elif credit>0 and debit==0: kind="income"; amount=str(credit)
                    else: raise ValueError("Exactly one of debit or credit must be positive.")
                category=cat.get((kind,row["category"].casefold())); account=accounts.get(row["account"].casefold())
                if not category or not account: raise ValueError("Category or account not found; use your existing names.")
                s=TransactionSerializer(data={"type":kind,"title":row["title"],"amount":amount,"category":category.pk,"account":account.pk,"date":row["date"],"payment_method":row["payment_method"],"description":row.get("description","")},context={"request":request})
                if not s.is_valid(): raise ValueError(str(s.errors))
                d=s.validated_data
                key=hashlib.sha256(json.dumps([str(d["date"]),d["title"],str(d["amount"]),kind,category.pk,account.pk,d["payment_method"],row.get("reference","")],ensure_ascii=False).encode()).hexdigest()
                valid.append((s,key))
            except (ValueError,InvalidOperation,KeyError,AttributeError) as e: invalid.append({"row":i,"error":str(e)})
        if invalid: return Response({"detail":"Import canceled. Fix invalid rows and try again.","errors":invalid[:50],"invalid_count":len(invalid)},status=400)
        if not valid: raise ValidationError("CSV does not contain any transactions.")
        imported=0; skipped=0; dates=set()
        with transaction.atomic():
            for s,key in valid:
                try:
                    with transaction.atomic(): 
                        if Transaction.objects.filter(user=request.user,import_key=key).exists(): skipped+=1; continue
                        obj=s.save(user=request.user,import_key=key)
                        imported+=1; dates.add(obj.date)
                except IntegrityError: skipped+=1
            update_budget_alerts(request.user,dates)
        return Response({"imported":imported,"skipped":skipped})

def neutralize(value):
    value=str(value)
    return "'"+value if value.lstrip().startswith(("=","+","-","@")) or value.startswith(("\t","\r","\n")) else value

class ReportView(APIView):
    @extend_schema(parameters=[OpenApiParameter("start",OpenApiTypes.DATE),OpenApiParameter("end",OpenApiTypes.DATE),OpenApiParameter("file_type",str,enum=["csv","xlsx","pdf"])],responses={200:OpenApiTypes.BINARY})
    def get(self,request):
        try: start,end=date_range(request.query_params)
        except ValueError as e: raise ValidationError(str(e))
        qs=transaction_filters(Transaction.objects.filter(user=request.user,date__range=(start,end)).select_related("category","account"),request.query_params)
        kind=request.query_params.get("file_type","csv")
        if kind not in ("csv","xlsx","pdf"): raise ValidationError("Choose CSV, XLSX or PDF.")
        if qs.count()>10000: raise ValidationError("Use a shorter date range (10,000 rows max).")
        currency=Profile.objects.get_or_create(user=request.user)[0].currency
        header=["Date","Title","Payee / payer","Type",f"Amount ({currency})","Category","Account","Payment method","Description"]
        rows=[[str(t.date),t.title,t.payee,t.type,t.amount,t.category.name,t.account.name,t.payment_method,t.description] for t in qs]
        if kind=="csv":
            response=HttpResponse(content_type="text/csv; charset=utf-8")
            response.write("\ufeff"); writer=csv.writer(response); writer.writerow(header)
            for r in rows: writer.writerow([neutralize(v) if isinstance(v,str) else v for v in r])
        elif kind=="xlsx":
            from openpyxl import Workbook
            from openpyxl.styles import Font
            wb=Workbook(); ws=wb.active; ws.title="Transactions"; ws.append(header)
            for cell in ws[1]: cell.font=Font(bold=True)
            for r in rows: ws.append([neutralize(v) if isinstance(v,str) else float(v) for v in r])
            ws.freeze_panes="A2"; ws.auto_filter.ref=ws.dimensions
            from openpyxl.utils import get_column_letter
            for i,width in enumerate([14,30,25,14,18,23,23,20,40],1): ws.column_dimensions[get_column_letter(i)].width=width
            stream=io.BytesIO(); wb.save(stream)
            response=HttpResponse(stream.getvalue(),content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        else:
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
            from reportlab.lib import colors
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.lib.pagesizes import A4, landscape
            from xml.sax.saxutils import escape
            stream=io.BytesIO(); doc=SimpleDocTemplate(stream,pagesize=landscape(A4),leftMargin=30,rightMargin=30,topMargin=32,bottomMargin=32)
            styles=getSampleStyleSheet(); result=totals(qs)
            story=[Paragraph("Pennywise | Financial report",styles["Title"]),Paragraph(f"{start} to {end} · {currency}",styles["Normal"]),Spacer(1,12),Paragraph(f"Income: {currency} {result['income']} &nbsp; | &nbsp; Expenses: {currency} {result['expense']} &nbsp; | &nbsp; Net: {currency} {result['balance']}",styles["Heading2"]),Spacer(1,14)]
            cellstyle=styles["BodyText"].clone("cell",fontSize=8,leading=10)
            data=[header[:8]]+[[Paragraph(escape(str(v)),cellstyle) for v in r[:8]] for r in rows]
            table=Table(data,colWidths=[68,120,110,56,90,88,91,110],repeatRows=1)
            table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#24364b")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"),("FONTSIZE",(0,0),(-1,0),8),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#edf3f7")]),("VALIGN",(0,0),(-1,-1),"TOP"),("BOTTOMPADDING",(0,0),(-1,-1),8)]))
            story.append(table)
            def footer(canvas,doc):
                canvas.setFont("Helvetica",9); canvas.setFillColor(colors.grey); canvas.drawRightString(landscape(A4)[0]-30,15,f"Page {doc.page}")
            doc.build(story,onFirstPage=footer,onLaterPages=footer); response=HttpResponse(stream.getvalue(),content_type="application/pdf")
        response["Content-Disposition"]=f'attachment; filename="pennywise-{start}-{end}.{kind}"'
        return response
