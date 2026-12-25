"""Remove attachment metadata without modifying financial transactions or deleting files on disk."""
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("tracker", "0002_transaction_payee_transactionreceipt")]
    operations = [migrations.DeleteModel(name="TransactionReceipt")]
