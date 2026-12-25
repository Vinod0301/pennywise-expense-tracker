from datetime import date, timedelta
from decimal import Decimal
from django.db.models import Sum, Q
from django.db.models.functions import TruncDay, TruncWeek, TruncMonth, TruncYear
from django.utils import timezone
from .models import Category, Account, Profile, Transaction, Budget, BudgetAlert

def create_defaults(user):
    Profile.objects.get_or_create(user=user)
    for kind, categories in {"expense":[("Food","#e7a14b"),("Shopping","#a78bfa"),("Transport","#67b5f5"),("Housing","#5d81ec"),("Utilities","#18a589"),("Entertainment","#ec7792"),("Health","#ef795d"),("Other","#94a3b8")],"income":[("Salary","#18a589"),("Freelance","#67b5f5"),("Other income","#94a3b8")]}.items():
        for name,color in categories:
            Category.objects.get_or_create(user=user,name=name,type=kind,defaults={"color":color})
    Account.objects.get_or_create(user=user,name="Cash",defaults={"type":"Cash"})

def month_next(d):
    return date(d.year+(d.month==12),1 if d.month==12 else d.month+1,1)

def budget_status(budget):
    if hasattr(budget,"_status"): return budget._status
    qs=Transaction.objects.filter(user=budget.user,type="expense",date__gte=budget.month,date__lt=month_next(budget.month))
    if budget.category_id: qs=qs.filter(category=budget.category)
    spent=qs.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    budget._status={"spent":spent,"remaining":budget.limit-spent,"utilization":round(float(spent/budget.limit)*100,1)}
    return budget._status

def update_budget_alerts(user,dates):
    for month in {d.replace(day=1) for d in dates}:
        for budget in Budget.objects.filter(user=user,month=month):
            pct=budget_status(budget)["spent"]/budget.limit*100
            for threshold in (80,100):
                if pct>=threshold: BudgetAlert.objects.get_or_create(user=user,budget=budget,threshold=threshold)

def date_range(params):
    today=timezone.localdate()
    try:
        start=date.fromisoformat(params.get("start",today.replace(day=1).isoformat()))
        end=date.fromisoformat(params.get("end",today.isoformat()))
    except (ValueError,TypeError): raise ValueError("Dates must use YYYY-MM-DD.")
    if start>end: raise ValueError("Start date must not be after end date.")
    if (end-start).days>3660: raise ValueError("Date range must be at most 10 years.")
    return start,end

def totals(qs):
    sums=qs.aggregate(income=Sum("amount",filter=Q(type="income")),expense=Sum("amount",filter=Q(type="expense")))
    income=sums["income"] or Decimal("0"); expense=sums["expense"] or Decimal("0")
    return {"income":str(income),"expense":str(expense),"balance":str(income-expense),"savings_rate":round(float((income-expense)/income*100),1) if income else None}

def analytics(user,start,end,group):
    qs=Transaction.objects.filter(user=user,date__range=(start,end))
    summary=totals(qs)
    days=(end-start).days+1
    prev_start=start-timedelta(days=days); prev_end=start-timedelta(days=1)
    previous=totals(Transaction.objects.filter(user=user,date__range=(prev_start,prev_end)))
    # Exact previous calendar month when the range covers month-to-date.
    if start.day==1 and start.month==end.month and start.year==end.year:
        prev_start=(start-timedelta(days=1)).replace(day=1)
        prev_end=min(start-timedelta(days=1),prev_start+timedelta(days=days-1))
        previous=totals(Transaction.objects.filter(user=user,date__range=(prev_start,prev_end)))
    expense=Decimal(summary["expense"])
    prev=Decimal(previous["expense"])
    categories=list(qs.filter(type="expense").values("category__name","category__color").annotate(total=Sum("amount")).order_by("-total"))
    categories=[{"name":x["category__name"],"color":x["category__color"],"total":str(x["total"])} for x in categories]
    methods=[{"name":x["payment_method"],"total":str(x["total"])} for x in qs.filter(type="expense").values("payment_method").annotate(total=Sum("amount")).order_by("-total")]
    trunc={"day":TruncDay,"week":TruncWeek,"month":TruncMonth,"year":TruncYear}[group]
    trends=[{"date":x["period"].isoformat(),**{k:str(x[k] or 0) for k in ["income","expense"]}} for x in qs.annotate(period=trunc("date")).values("period").annotate(income=Sum("amount",filter=Q(type="income")),expense=Sum("amount",filter=Q(type="expense"))).order_by("period")]
    by_date={x["date"]:x for x in trends}
    cursor={"day":start,"week":start-timedelta(days=start.weekday()),"month":start.replace(day=1),"year":start.replace(month=1,day=1)}[group]
    trends=[]
    while cursor<=end:
        key=cursor.isoformat()
        trends.append(by_date.get(key,{"date":key,"income":"0","expense":"0"}))
        if group=="day": cursor+=timedelta(days=1)
        elif group=="week": cursor+=timedelta(days=7)
        elif group=="month": cursor=month_next(cursor)
        else: cursor=cursor.replace(year=cursor.year+1)
    summary.update({"average_daily_expense":str((expense/days).quantize(Decimal("0.01"))),"count":qs.count(),"expense_change":round(float((expense-prev)/prev*100),1) if prev else None,"top_category":categories[0]["name"] if categories else None})
    insights=[]
    if categories and expense: insights.append(f"{categories[0]['name']} accounts for {Decimal(categories[0]['total'])/expense*100:.1f}% of spending during this period.")
    if prev: insights.append(f"Spending {'increased' if expense>prev else 'decreased' if expense<prev else 'was unchanged'} by {abs(summary['expense_change']):.1f}% compared with the prior comparison period." if expense!=prev else "Spending was unchanged from the prior comparison period.")
    if summary["savings_rate"] is not None: insights.append(f"Your net income is {summary['savings_rate']:.1f}% of recorded income during this period.")
    return {"summary":summary,"previous":previous,"previous_range":{"start":prev_start,"end":prev_end},"categories":categories,"methods":methods,"trends":trends,"insights":insights}
