from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase
from openpyxl import load_workbook
from .models import Transaction, Category, Account, Budget, BudgetAlert
from .services import create_defaults
User=get_user_model()

class FinanceTests(APITestCase):
    def setUp(self):
        self.a=User.objects.create_user(username="a@example.test",email="a@example.test",password="GoodTest!2455")
        self.b=User.objects.create_user(username="b@example.test",email="b@example.test",password="GoodTest!2455")
        for user in [self.a,self.b]: create_defaults(user)
        self.food=Category.objects.get(user=self.a,name="Food")
        self.salary=Category.objects.get(user=self.a,name="Salary")
        self.cash=Account.objects.get(user=self.a,name="Cash")
        self.today=timezone.localdate()
        self.month=self.today.replace(day=1)
        self.client.force_authenticate(self.a)
    def post_tx(self,**overrides):
        data={"title":"Groceries","type":"expense","amount":"100.00","category":self.food.id,"account":self.cash.id,"date":str(self.today),"payment_method":"UPI",**overrides}
        return self.client.post("/api/transactions/",data,format="json")
    def test_registration_login_refresh_logout(self):
        self.client.force_authenticate(None)
        r=self.client.post("/api/auth/register/",{"email":"C@EXAMPLE.TEST","name":"C User","password":"AUnique!Password339"},format="json")
        self.assertEqual(r.status_code,201,r.data)
        self.assertTrue(Account.objects.filter(user__username="c@example.test").exists())
        r=self.client.post("/api/auth/login/",{"username":"c@example.test","password":"AUnique!Password339"},format="json")
        self.assertEqual(r.status_code,200,r.data)
        refresh=r.data["refresh"]; access=r.data["access"]
        self.client.credentials(HTTP_AUTHORIZATION="Bearer "+access)
        self.assertEqual(self.client.get("/api/profile/").status_code,200)
        rotated=self.client.post("/api/auth/refresh/",{"refresh":refresh},format="json")
        self.assertEqual(rotated.status_code,200)
        self.assertEqual(self.client.post("/api/auth/refresh/",{"refresh":refresh},format="json").status_code,401)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer "+rotated.data["access"])
        self.assertEqual(self.client.post("/api/auth/logout/",{"refresh":rotated.data["refresh"]},format="json").status_code,204)
        self.assertEqual(self.client.post("/api/auth/refresh/",{"refresh":rotated.data["refresh"]},format="json").status_code,401)
    def test_user_isolation(self):
        r=self.post_tx(); self.assertEqual(r.status_code,201,r.data); pk=r.data["id"]
        self.client.force_authenticate(self.b)
        self.assertEqual(self.client.get("/api/transactions/").data["count"],0)
        for action in ["get","delete"]:
            self.assertEqual(getattr(self.client,action)(f"/api/transactions/{pk}/").status_code,404)
        self.assertEqual(self.client.patch(f"/api/transactions/{pk}/",{"title":"Changed"},format="json").status_code,404)
        self.assertEqual(self.post_tx().status_code,400)
        self.assertEqual(self.client.get("/api/analytics/").data["summary"]["count"],0)
    def test_validation_and_filters(self):
        for options in [{"amount":"0"},{"amount":"-3"},{"date":str(self.today+timedelta(days=1))},{"category":self.salary.id}]:
            self.assertEqual(self.post_tx(**options).status_code,400)
        r=self.post_tx(); self.assertEqual(r.status_code,201,r.data)
        self.assertEqual(self.client.get("/api/transactions/?search=Groceries&min_amount=99&max_amount=101").data["count"],1)
        self.assertEqual(self.client.get("/api/transactions/?type=income").data["count"],0)
        self.assertEqual(self.client.delete(f"/api/categories/{self.food.pk}/").status_code,400)
        self.assertEqual(self.client.patch(f"/api/transactions/{r.data['id']}/",{"amount":"120.55"},format="json").status_code,200)
        self.assertEqual(self.client.delete(f"/api/transactions/{r.data['id']}/").status_code,204)
    def test_analytics_and_balance(self):
        self.assertEqual(self.post_tx(amount="125.50").status_code,201)
        self.assertEqual(self.post_tx(type="income",category=self.salary.id,amount="1000.00").status_code,201)
        r=self.client.get("/api/analytics/?group=month");self.assertEqual(r.status_code,200,r.data)
        s=r.data["summary"]
        self.assertEqual(Decimal(s["income"]),Decimal("1000"))
        self.assertEqual(Decimal(s["expense"]),Decimal("125.50"))
        self.assertEqual(Decimal(s["balance"]),Decimal("874.50"))
        self.assertEqual(r.data["categories"][0]["name"],"Food")
        self.assertEqual(Decimal(self.client.get("/api/accounts/").data[0]["balance"]),Decimal("874.50"))
        self.assertEqual(self.client.get("/api/analytics/?start=bad").status_code,400)
    def test_budget_alerts_and_duplicate(self):
        data={"category":self.food.pk,"month":str(self.month),"limit":"100.00"}
        r=self.client.post("/api/budgets/",data,format="json");self.assertEqual(r.status_code,201,r.data)
        self.assertEqual(self.client.post("/api/budgets/",data,format="json").status_code,400)
        self.post_tx(amount="81");self.post_tx(amount="19")
        r=self.client.get("/api/budgets/");self.assertEqual(r.data[0]["utilization"],100)
        self.assertEqual(BudgetAlert.objects.filter(user=self.a).count(),2)
        self.post_tx(amount="10");self.assertEqual(BudgetAlert.objects.count(),2)
        self.assertEqual(self.client.post("/api/notifications/read_all/").status_code,204)
        self.assertFalse(BudgetAlert.objects.filter(read=False).exists())
    def test_no_image_upload_or_attachment_endpoints(self):
        payload={"title":"Groceries","type":"expense","amount":"100.00","category":self.food.pk,"account":self.cash.pk}
        file=SimpleUploadedFile("picture.png",b"not an image",content_type="image/png")
        self.assertEqual(self.client.post("/api/transactions/",{**payload,"receipt":file},format="multipart").status_code,415)
        self.assertEqual(self.client.post("/api/transactions/",{**payload,"receipt_files":["example"]},format="json").status_code,400)
        self.assertEqual(Transaction.objects.count(),0)
        r=self.client.post("/api/transactions/",payload,format="json")
        self.assertEqual(r.status_code,201,r.data)
        self.assertFalse({"receipt","receipt_files","receipts","has_receipt","remove_receipt_ids"} & set(r.data))
        pk=r.data["id"]
        for url in [f"/api/transactions/{pk}/receipt/",f"/api/transactions/{pk}/receipts/1/","/api/receipts/scan/"]:
            self.assertEqual(self.client.get(url).status_code,404)
            self.assertEqual(self.client.post(url,{},format="json").status_code,404)
        self.assertEqual(self.client.patch(f"/api/transactions/{pk}/",{"receipt_files":["example"]},format="json").status_code,400)

    def test_manual_transaction_required_fields(self):
        payload={"title":"Groceries","type":"expense","amount":"100.00","category":self.food.pk,"account":self.cash.pk,"payee":"Convenience store"}
        for field in ("title","type","amount","category","account"):
            data={k:v for k,v in payload.items() if k!=field}
            r=self.client.post("/api/transactions/",data,format="json")
            self.assertEqual(r.status_code,400,r.data)
            self.assertIn(field,r.data)
        r=self.client.post("/api/transactions/",payload,format="json")
        self.assertEqual(r.status_code,201,r.data)
        self.assertEqual(r.data["payee"],"Convenience store")
        self.assertEqual(self.client.get("/api/transactions/?search=Convenience").data["count"],1)
        r=self.client.patch(f"/api/transactions/{r.data['id']}/",{"payee":"","description":"Updated"},format="json")
        self.assertEqual(r.status_code,200,r.data)
        self.assertEqual(r.data["payee"],"")

    def test_csv_import_atomic_and_dedupe(self):
        header="date,title,type,amount,category,account,payment_method,reference\n"
        line=f"{self.today},Bank grocery,expense,125,Food,Cash,UPI,REF-1\n"
        def imp(text): return self.client.post("/api/import/",{"file":SimpleUploadedFile("bank.csv",text.encode())},format="multipart")
        self.assertEqual(imp(header+line+line.replace("Food","Missing")).status_code,400)
        self.assertEqual(Transaction.objects.count(),0)
        one=imp(header+line);self.assertEqual(one.status_code,200,one.data);self.assertEqual(one.data["imported"],1)
        two=imp(header+line);self.assertEqual(two.data["skipped"],1)
        self.assertEqual(Transaction.objects.count(),1)
        debit=f"date,title,debit,credit,category,account,payment_method\n{self.today},Bank salary,,250,Salary,Cash,Bank Transfer\n"
        self.assertEqual(imp(debit).data["imported"],1)
    def test_reports(self):
        self.post_tx(title="=1+1")
        for kind in ["csv","xlsx","pdf"]:
            r=self.client.get("/api/reports/?file_type="+kind)
            self.assertEqual(r.status_code,200,getattr(r,"data",None))
            self.assertIn(kind,r["Content-Disposition"])
            if kind=="csv": self.assertIn(b"'=1+1",r.content)
            if kind=="xlsx": self.assertEqual(load_workbook(BytesIO(r.content)).active["B2"].value,"'=1+1")
            if kind=="pdf": self.assertTrue(r.content.startswith(b"%PDF"))
    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_password_reset(self):
        self.client.force_authenticate(None)
        response=self.client.post("/api/auth/password-reset/",{"email":self.a.email},format="json")
        self.assertEqual(response.status_code,200);self.assertEqual(len(mail.outbox),1)
        from urllib.parse import urlparse,parse_qs
        link=mail.outbox[0].body.split("password: ")[-1]; q=parse_qs(urlparse(link).query)
        r=self.client.post("/api/auth/password-reset/confirm/",{"uid":q["reset"][0],"token":q["token"][0],"password":"Updated!Password2455"},format="json")
        self.assertEqual(r.status_code,200,r.data)
        self.a.refresh_from_db();self.assertTrue(self.a.check_password("Updated!Password2455"))

    def test_password_change_current_password_and_revokes_session(self):
        self.client.force_authenticate(None)
        login=self.client.post("/api/auth/login/",{"username":self.a.username,"password":"GoodTest!2455"},format="json")
        self.assertEqual(login.status_code,200,login.data)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer "+login.data["access"])
        url="/api/profile/change-password/"
        values={"current_password":"wrong","new_password":"Updated!Password4499","confirm_password":"Updated!Password4499"}
        self.assertEqual(self.client.post(url,values,format="json").status_code,400)
        values["current_password"]="GoodTest!2455"
        self.assertEqual(self.client.post(url,values,format="json").status_code,200)
        self.assertEqual(self.client.get("/api/profile/").status_code,401)
        self.client.credentials()
        self.assertEqual(self.client.post("/api/auth/refresh/",{"refresh":login.data["refresh"]},format="json").status_code,401)
        self.assertEqual(self.client.post("/api/auth/login/",{"username":self.a.username,"password":values["new_password"]},format="json").status_code,200)

    def test_inline_account_create_reuse_and_validation(self):
        payload={"title":"Typed payment source","type":"expense","amount":"99.50","category":self.food.id,"date":str(self.today),"payment_method":"UPI","new_account_name":"HDFC Savings 1234","new_account_type":"Bank"}
        r=self.client.post("/api/transactions/",payload,format="json")
        self.assertEqual(r.status_code,201,r.data)
        self.assertEqual(r.data["account_name"],"HDFC Savings 1234")
        a=Account.objects.get(user=self.a,name="HDFC Savings 1234")
        self.assertEqual(a.type,"Bank")
        self.assertEqual(a.opening_balance,0)
        r2=self.client.post("/api/transactions/",{**payload,"new_account_name":"hdfc savings 1234","new_account_type":"Wallet"},format="json")
        self.assertEqual(r2.status_code,201,r2.data)
        self.assertEqual(r2.data["account"],a.pk)
        a.refresh_from_db();self.assertEqual(a.type,"Bank")
        r3=self.client.patch(f"/api/transactions/{r.data['id']}/",{"new_account_name":"Travel wallet","new_account_type":"Wallet"},format="json")
        self.assertEqual(r3.status_code,200,r3.data)
        self.assertEqual(r3.data["account_name"],"Travel wallet")
        self.assertEqual(self.client.post("/api/transactions/",{**payload,"new_account_name":"Never create","amount":"-10"},format="json").status_code,400)
        self.assertFalse(Account.objects.filter(name="Never create").exists())
        self.assertEqual(self.client.post("/api/transactions/",{**payload,"account":self.cash.pk},format="json").status_code,400)
        self.assertEqual(self.client.get("/api/accounts/").status_code,200)
        self.client.force_authenticate(self.b)
        self.assertFalse(any(x["name"]=="HDFC Savings 1234" for x in self.client.get("/api/accounts/").data))
