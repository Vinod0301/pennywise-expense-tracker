from datetime import date,timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from tracker.models import Account, Category, Budget, Transaction
from tracker.services import create_defaults, update_budget_alerts

class Command(BaseCommand):
    help="Create a local sample account with six months of fictional financial records."
    @transaction.atomic
    def handle(self,*args,**options):
        email="demo@pennywise.test"
        User=get_user_model()
        if User.objects.filter(username=email).exists():
            self.stdout.write("Demo user already exists; no data changed."); return
        user=User.objects.create_user(username=email,email=email,first_name="Demo User",password="DemoPass!2026")
        create_defaults(user)
        bank=Account.objects.create(user=user,name="SBI Savings",type="Bank",opening_balance=Decimal("12000"))
        wallet=Account.objects.create(user=user,name="Digital Wallet",type="Wallet",opening_balance=Decimal("500"))
        cash=Account.objects.get(user=user,name="Cash")
        cats={(c.type,c.name):c for c in Category.objects.filter(user=user)}
        today=timezone.localdate()
        samples=[
            (1,"Monthly salary","income","Salary",35000,"Bank Transfer",bank),
            (2,"Apartment rent","expense","Housing",9000,"UPI",bank),
            (3,"Weekly groceries","expense","Food",1850,"UPI",bank),
            (5,"Mobile recharge","expense","Utilities",349,"UPI",wallet),
            (6,"Metro pass","expense","Transport",650,"UPI",bank),
            (7,"Coffee and lunch","expense","Food",490,"Cash",cash),
            (9,"Freelance design","income","Freelance",4500,"Bank Transfer",bank),
            (11,"Electricity bill","expense","Utilities",1250,"UPI",bank),
            (13,"Weekend shopping","expense","Shopping",2600,"Credit Card",bank),
            (15,"Dinner with friends","expense","Food",1350,"UPI",bank),
            (17,"Movie night","expense","Entertainment",750,"UPI",wallet),
            (19,"Pharmacy","expense","Health",420,"Cash",cash),
            (21,"Grocery top-up","expense","Food",1820,"UPI",bank),
            (23,"Fuel recharge","expense","Transport",1200,"Debit Card",bank),
            (25,"Online courses","expense","Other",900,"UPI",bank),
        ]
        for offset in range(5,-1,-1):
            n=today.year*12+today.month-1-offset; year,month=divmod(n,12); month+=1
            for day,title,kind,cat,amt,method,account in samples:
                d=date(year,month,day)
                if d>today: continue
                factor=Decimal("1") if offset==0 or kind=="income" else Decimal(str(0.85+(offset%3)*.13))
                Transaction.objects.create(user=user,title=title,type=kind,category=cats[kind,cat],account=account,amount=(Decimal(amt)*factor).quantize(Decimal(".01")),date=d,payment_method=method)
        month=today.replace(day=1)
        for category,limit in [(None,25000),("Food",5500),("Housing",10000),("Shopping",2500),("Transport",3500)]:
            Budget.objects.create(user=user,category=cats["expense",category] if category else None,month=month,limit=limit)
        update_budget_alerts(user,[month])
        self.stdout.write(self.style.SUCCESS("Demo account created: demo@pennywise.test / DemoPass!2026 (local use only)"))
