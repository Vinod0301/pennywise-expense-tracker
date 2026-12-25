from django.contrib import admin
from .models import Profile, Category, Account, Transaction, Budget, BudgetAlert
for model in [Profile,Category,Account,Transaction,Budget,BudgetAlert]:
    admin.site.register(model)
