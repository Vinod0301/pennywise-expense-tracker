"""Resolve a user's payment source only from explicitly labelled receipt data."""
import re

# Canonical display names and common Indian bank abbreviations.
BANKS=[
 ("SBI Bank",r"\b(?:state\s+bank\s+of\s+india|sb[i1l])\b"),
 ("HDFC Bank",r"\bhdfc\b"),("ICICI Bank",r"\bicici\b"),
 ("Axis Bank",r"\baxis\s*(?:bank)?\b"),("Kotak Mahindra Bank",r"\bkotak(?:\s+mahindra)?\b"),
 ("Punjab National Bank",r"\b(?:punjab national bank|pnb)\b"),
 ("Bank of Baroda",r"\b(?:bank of baroda|bob)\b"),
 ("Union Bank of India",r"\bunion\s+bank(?:\s+of\s+india)?\b"),
 ("Canara Bank",r"\bcanara\b"),("Indian Bank",r"\bindian\s+bank\b"),
 ("Indian Overseas Bank",r"\b(?:indian overseas bank|iob)\b"),
 ("IDFC FIRST Bank",r"\bidfc(?:\s+first)?\b"),("YES Bank",r"\byes\s+bank\b"),
 ("IndusInd Bank",r"\bindusind\b"),("Federal Bank",r"\bfederal\s+bank\b"),
 ("AU Small Finance Bank",r"\bau\s+(?:small finance\s+)?bank\b"),
 ("Central Bank of India",r"\bcentral\s+bank\s+of\s+india\b"),
 ("Bank of India",r"\b(?:bank of india|boi)\b"),
 ("UCO Bank",r"\buco\s+bank\b"),("RBL Bank",r"\brbl\s+bank\b"),
 ("Airtel Payments Bank",r"\bairtel\s+(?:payments?\s+)?bank\b"),
 ("India Post Payments Bank",r"\b(?:india post payments bank|ippb)\b"),
 ("Paytm Payments Bank",r"\bpaytm\s+payments?\s+bank\b"),
 ("Jio Payments Bank",r"\bjio\s+payments?\s+bank\b"),
]
WALLETS=[("Paytm Wallet",r"\bpaytm\s+wallet\b"),("PhonePe Wallet",r"\bphonepe\s+wallet\b"),("Amazon Pay Wallet",r"\bamazon\s+pay\s+(?:wallet|balance)\b"),("Mobikwik Wallet",r"\bmobikwik\b")]

def identity(text,explicit=False):
    """Return a stable provider and masked last four; never copy full numbers or UPI IDs."""
    # Order matters for State Bank of India/Central Bank of India vs Bank of India.
    banks=[name for name,p in BANKS if re.search(p,text,re.I)]
    if len(banks)>1 and "Bank of India" in banks: banks.remove("Bank of India")
    wallets=[name for name,p in WALLETS if re.search(p,text,re.I)]
    providers=wallets+banks
    provider=providers[0] if len(providers)==1 else None
    suffix=re.search(r"(?:[xX*•●·]{2,}\s*[- ]*|(?:ending(?:\s+in)?|last\s*4|ending\s+with)\s*[: -]*)\s*(\d{4})(?!\d)",text,re.I)
    if not suffix and explicit and provider:
        suffix=re.search(r"(?:[-–—:]\s*|\b(?:account|a/c|card)\s+)(\d{4})(?!\d)\s*$",text,re.I)
    # A manually named account may contain a trailing four-digit nickname.
    if not explicit and not suffix:
        suffix=re.search(r"(?<!\d)(\d{4})\s*$",text)
    return provider,suffix.group(1) if suffix else None

def source_from_text(text,kind):
    lines=[re.sub(r"\s+"," ",l).strip() for l in text.splitlines() if l.strip()]
    if kind=="income":
        label=r"\b(?:credited\s+(?:to|into)|received\s+(?:in|into)|deposited\s+(?:to|into)|destination\s+account|to\s+account|account\s+credited)\b"
    else:
        label=r"\b(?:paid\s+from|debited\s+from|sent\s+from|payment\s+from|source\s+account|payer\s+account|from\s+account|funded\s+by|account\s+debited|bank\s+account\s+debited)\b"
    matches=[]
    for i,line in enumerate(lines):
        m=re.search(label,line,re.I)
        # Bare 'From:' on expenses and 'To:' on incomes are only accepted if they
        # contain a provider or masked account, not an unrelated person's name.
        if not m: m=re.match(r"^(?:from|paid by)\s*:" if kind=="expense" else r"^to\s*:",line,re.I)
        if not m: continue
        trailing=line[m.end():].strip(" :|-")
        provider,suffix=identity(trailing,explicit=True)
        # A label may be followed by provider and masked account on separate lines.
        for following in lines[i+1:i+3]:
            if re.search(r"\b(?:paid to|sent to|received from|transaction id|utr|reference|payee|amount|date|purpose|merchant|upi id|payment method|credited to|debited from)\b",following,re.I): break
            fp,fs=identity(following,explicit=True)
            if not provider and fp: provider=fp
            if not suffix and fs: suffix=fs
            if provider and suffix: break
            if not fp and not fs and provider: break
        if provider or suffix: matches.append((provider,suffix))
    full=set(matches)
    if len(full)>1:
        # Complementary lines such as "Paid from SBI" and "Account •••• 1234"
        # may identify the same account; incompatible candidates remain ambiguous.
        providers={p for p,s in full if p}; suffixes={s for p,s in full if s}
        if len(providers)>1 or len(suffixes)>1: return None,True
        return (next(iter(providers),None),next(iter(suffixes),None)),False
    return (next(iter(full)),False) if full else (None,False)

def suggest_account(user,texts,kind,method):
    from .models import Account
    accounts=list(Account.objects.filter(user=user))
    if method=="Cash":
        cash=next((a for a in accounts if a.name.lower()=="cash"),None)
        return ({"account":cash.pk,"account_name":cash.name} if cash else {"suggested_account_name":"Cash","suggested_account_type":"Cash"}),[]
    candidates=[]; ambiguous=False
    for text in texts:
        result,conflict=source_from_text(text,kind)
        ambiguous|=conflict
        if result: candidates.append(result)
    providers={p for p,s in candidates if p}; suffixes={s for p,s in candidates if s}
    if ambiguous or len(providers)>1 or len(suffixes)>1:
        return {},["Receipts show different possible payment accounts. Select the correct account manually."]
    provider=next(iter(providers),None); suffix=next(iter(suffixes),None)
    if not provider and not suffix:
        # Don't infer an account merely from a recipient bank or from the app brand.
        return {},[]
    possible=[]
    for a in accounts:
        ap,asuffix=identity(a.name)
        if provider and ap!=provider: continue
        if suffix and asuffix!=suffix: continue
        if provider or suffix: possible.append(a)
    display=(provider or "Account")+(f" •••• {suffix}" if suffix else "")
    if len(possible)==1:
        return {"account":possible[0].pk,"account_name":possible[0].name},[]
    if len(possible)>1:
        return {"account_hint":display},["More than one saved account matches the receipt. Select the correct one."]
    # If a bank matches several accounts without a recorded suffix, do not silently
    # create a duplicate; prompt the user to pick a saved account or confirm a new one.
    if provider and any(identity(a.name)[0]==provider for a in accounts):
        return {"account_hint":display},["Receipt account may correspond to an existing bank account. Select it or enter a new name."]
    account_type="Wallet" if provider and ("Wallet" in provider) else "Credit Card" if method=="Credit Card" else "Bank"
    return {"suggested_account_name":display[:60],"suggested_account_type":account_type},["Check the detected account name. A new account will only be saved if you confirm the transaction."]
