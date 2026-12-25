"""Local receipt recognition. OCR suggestions are never persisted until confirmed."""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import io
import re
import subprocess
import time
import threading
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageOps, ImageStat, UnidentifiedImageError
from django.conf import settings
from django.utils import timezone
from rest_framework.exceptions import ValidationError

MAX_FILES = 6
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_TOTAL_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 18_000_000
MIME = {".pdf":"application/pdf",".png":"image/png",".jpg":"image/jpeg",".jpeg":"image/jpeg"}

def verify_file(file):
    if file.size > MAX_FILE_BYTES or file.size <= 0:
        raise ValidationError("Each receipt must be between 1 byte and 5 MB.")
    ext=Path(file.name).suffix.lower()
    header=file.read(12); file.seek(0)
    valid=(ext==".pdf" and header.startswith(b"%PDF-")) or (ext==".png" and header.startswith(b"\x89PNG\r\n\x1a\n")) or (ext in (".jpg",".jpeg") and header.startswith(b"\xff\xd8\xff"))
    if not valid: raise ValidationError("Only PDF, PNG and JPEG receipts are accepted.")
    if ext != ".pdf":
        try:
            image=Image.open(file)
            if image.width*image.height>MAX_PIXELS: raise ValidationError("Receipt image is too large (18 megapixels maximum).")
            image.verify()
        except (UnidentifiedImageError,OSError,Image.DecompressionBombError,ValueError):
            raise ValidationError("Receipt image is damaged or unreadable.")
        finally: file.seek(0)
    return file

def verify_files(files):
    if len(files)>MAX_FILES: raise ValidationError(f"Attach no more than {MAX_FILES} receipts per transaction.")
    if sum(f.size for f in files)>MAX_TOTAL_BYTES: raise ValidationError("Combined receipt size must not exceed 20 MB.")
    return [verify_file(f) for f in files]

_ocr_lock=threading.Lock()

@lru_cache(maxsize=1)
def rapidocr_engine():
    from rapidocr_onnxruntime import RapidOCR
    # Models are supplied in the dependency wheel. CPU only; no external service.
    return RapidOCR(intra_op_num_threads=2,inter_op_num_threads=1)

def rapidocr_text(img,deadline):
    remaining=deadline-time.monotonic()
    if remaining<=0 or not _ocr_lock.acquire(timeout=remaining): raise TimeoutError()
    try:
        if deadline<=time.monotonic(): raise TimeoutError()
        # Dark-mode payment screenshots often have white text and a dark background.
        # Normalize them to dark text before running the packaged OCR model.
        img=img.convert("RGB")
        if ImageStat.Stat(img.convert("L")).median[0]<110:
            img=ImageOps.invert(img)
        buf=io.BytesIO();img.save(buf,format="PNG")
        results,_=rapidocr_engine()(buf.getvalue())
        if not results: return ""
        # Merge OCR boxes on the same visual line to keep labels and values together.
        rows=[]
        boxes=[]
        for bbox,text,score in results:
            if float(score)<0.50 or not str(text).strip(): continue
            x=min(float(p[0]) for p in bbox)
            y0=min(float(p[1]) for p in bbox);y1=max(float(p[1]) for p in bbox)
            boxes.append(((y0+y1)/2,x,max(8,y1-y0),str(text).strip()))
        for y,x,h,text in sorted(boxes):
            if rows and abs(y-rows[-1]["y"])<=min(h,rows[-1]["h"])*0.50:
                rows[-1]["items"].append((x,text))
            else: rows.append({"y":y,"h":h,"items":[(x,text)]})
        return "\n".join(" ".join(t for _,t in sorted(row["items"])) for row in rows)[:16000]
    finally: _ocr_lock.release()

def ocr_image(img, deadline):
    # Bound image size and process entirely locally. Tesseract is optional.
    img=ImageOps.exif_transpose(img).convert("RGB")
    img.thumbnail((2400,2400))
    if img.width < 850:
        ratio=min(2,850/max(1,img.width))
        img=img.resize((int(img.width*ratio),int(img.height*ratio)))
    selected=getattr(settings,"RECEIPT_OCR_ENGINE","auto").lower()
    if selected!="rapidocr":
        gray=ImageOps.autocontrast(img.convert("L"))
        buf=io.BytesIO();gray.save(buf,format="PNG")
        remaining=deadline-time.monotonic()
        if remaining<=0: raise TimeoutError()
        try:
            result=subprocess.run([settings.TESSERACT_CMD,"stdin","stdout","-l","eng","--psm","6"],input=buf.getvalue(),capture_output=True,timeout=min(12,remaining),check=True)
            text=result.stdout.decode("utf-8",errors="replace")[:16000]
            # If the installed OCR successfully captured the amount, use its text.
            if selected=="tesseract" or (text.strip() and extract(text).get("amount")): return text
        except (FileNotFoundError,subprocess.CalledProcessError,subprocess.TimeoutExpired):
            if selected=="tesseract": raise
    # Works even when Tesseract is not installed, including a fresh Windows setup.
    return rapidocr_text(img,deadline)

def read_text(file, deadline):
    file.seek(0)
    if Path(file.name).suffix.lower()==".pdf":
        # Text-first PDF extraction, raster fallback for first two pages.
        import pypdfium2 as pdfium
        doc=pdfium.PdfDocument(file.read())
        output=[]
        try:
            for i in range(min(2,len(doc))):
                page=doc[i]
                try:
                    textpage=page.get_textpage()
                    try: txt=textpage.get_text_range()
                    finally: textpage.close()
                    if len(txt.strip())>=40: output.append(txt)
                    else:
                        w,h=page.get_size()
                        if w<=0 or h<=0: continue
                        scale=min(2.5,2400/max(w,h))
                        bitmap=page.render(scale=scale)
                        try: output.append(ocr_image(bitmap.to_pil().copy(),deadline))
                        finally: bitmap.close()
                finally: page.close()
        finally: doc.close(); file.seek(0)
        return "\n".join(output)[:16000]
    try:
        with Image.open(file) as img: return ocr_image(img,deadline)
    finally: file.seek(0)

NUMBER=r"(?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d{1,2})?"
CURRENCY=r"(?:₹|INR\b|Rs\.?\s*|\$|USD\b|€|EUR\b|£|GBP\b)"
TOTAL=re.compile(r"\b(?:grand\s+total|net\s+(?:amount|payable)|total\s+(?:amount|paid|payable|due)|amount\s+(?:paid|received|debited|credited|payable)|transaction\s+amount|payment\s+amount|amount|total)\b",re.I)
IGNORE_AMOUNT=re.compile(r"sub\s*total|tax|gst|discount|balance|tip|fee|cashback|change|reference|transaction\s*id|utr",re.I)
def number(s):
    try:
        n=Decimal(s.replace(",",""))
        return f"{n:.2f}" if 0<n<=Decimal("999999999999.99") else None
    except InvalidOperation: return None

def amount_candidates(lines):
    result=[]
    for i,line in enumerate(lines):
        if IGNORE_AMOUNT.search(line) or not line.strip(): continue
        match=TOTAL.search(line)
        if match:
            tail=line[match.end():].strip(" :|=-")
            m=re.search(r"(?:"+CURRENCY+r"\s*)?("+NUMBER+r")(?![\d,])",tail)
            if not m and i+1<len(lines):
                m=re.fullmatch(r"\s*(?:"+CURRENCY+r"\s*)?("+NUMBER+r")\s*",lines[i+1])
            if m:
                value=number(m.group(1))
                if value: result.append((100 if re.search(r"grand|net|paid|payable|received|debited|credited|transaction|payment",match.group(),re.I) else 80,value))
        for m in re.finditer(CURRENCY+r"\s*("+NUMBER+r")(?![\d,])",line,re.I):
            value=number(m.group(1))
            if value: result.append((55,value))
        # The bundled model sometimes omits the rupee sign or mistakes it for
        # a single non-Latin glyph. A standalone decimal remains a useful low-
        # confidence amount candidate; never parse longer reference numbers.
        candidate=re.fullmatch(r"\s*[^\x00-\x7F\d]?\s*("+NUMBER+r")\s*",line)
        if candidate:
            previous=lines[i-1] if i else ""
            raw=candidate.group(1)
            if not re.search(r"\b(?:utr|reference|transaction\s*id|account|a/c|phone|mobile|card|date|ending|debited from|credited to)\b",previous,re.I):
                if "." in raw:
                    value=number(raw)
                    if value: result.append((25,value))
                elif len(raw.replace(",",""))<=6 and re.search(r"paid|payment|receipt|transaction successful|invoice"," ".join(lines),re.I):
                    value=number(raw)
                    if value: result.append((15,value))
    if not result: return None,False
    highest=max(score for score,_ in result)
    vals={val for score,val in result if score==highest}
    return (next(iter(vals)),False) if len(vals)==1 else (None,True)

MONTHS="Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?"
def parse_date(text):
    found=[]
    for pattern,formats in [
        (r"\b\d{4}[-/]\d{1,2}[-/]\d{1,2}\b",["%Y-%m-%d","%Y/%m/%d"]),
        (r"\b\d{1,2}[-/.]\d{1,2}[-/.]\d{4}\b",["%d/%m/%Y","%d-%m-%Y","%d.%m.%Y"]),
        (rf"\b\d{{1,2}}[\s-]+(?:{MONTHS})[\s,-]+\d{{4}}\b",["%d %b %Y","%d %B %Y"]),
        (rf"\b(?:{MONTHS})\s+\d{{1,2}}(?:,\s*|\s+)\d{{4}}\b",["%b %d %Y","%B %d %Y"])
    ]:
        for m in re.finditer(pattern,text,re.I):
            for fmt in formats:
                try:
                    d=datetime.strptime(re.sub(r"\s+"," ",m.group().replace(","," ").replace("-"," ") if "%b" in fmt or "%B" in fmt else m.group().replace(",","")).strip(),fmt).date()
                    if date(1990,1,1)<=d<=timezone.localdate(): found.append(d.isoformat())
                    break
                except ValueError: continue
    return found[0] if len(set(found))==1 else None

def labelled_value(lines, patterns):
    for i,line in enumerate(lines):
        for pattern in patterns:
            match=re.match(pattern,line,re.I)
            if match:
                value=line[match.end():].strip(" :|-")
                if not value and i+1<len(lines): value=lines[i+1].strip(" :|-")
                if value and len(value)<=150 and re.search(r"[A-Za-z]",value) and not re.match(r"^(?:transaction|upi id|reference|utr|amount|date|status|bank account)\b",value,re.I):
                    return value
    return ""

def extract(text):
    lines=[re.sub(r"\s+"," ",line).strip() for line in text.splitlines() if line.strip()]
    clean="\n".join(lines)
    amount,ambiguous=amount_candidates(lines)
    received=bool(re.search(r"\b(?:received from|money received|amount credited|payment received|credited to your|credited to|credit to)\b",clean,re.I))
    paid=bool(re.search(r"\b(?:paid to|payment to|payment sent|amount debited|debited from|sent to|paid from|paid successfully|payment\s*successful|transaction\s*successful)\b",clean,re.I))
    kind="income" if received and not re.search(r"\b(?:paid to|debited from|sent to)\b",clean,re.I) else "expense" if paid or re.search(r"\b(invoice|receipt|bill|purchase)\b",clean,re.I) else None
    payee_patterns=[r"^(?:paid to|payment to|sent to|received from|payee(?: name)?|merchant(?: name)?|beneficiary(?: name)?|billed by|recipient(?: name)?)\b\s*[:|-]?\s*",r"^(?:from)\s*[:|-]\s*" if kind=="income" else r"^(?:to)\s*[:|-]\s*"]
    payee=labelled_value(lines,payee_patterns)
    if not payee:
        # Invoice headers commonly contain the business name, but avoid app branding and numeric metadata.
        for line in lines[:4]:
            if 3<=len(line)<=80 and re.search(r"[A-Za-z]{3}",line) and not re.search(r"\d|₹|\$|\b(?:payment|receipt|invoice|transaction|success|phonepe|paytm|google pay|gpay|upi|bank|total|paid|date|tax)\b",line,re.I):
                if kind=="expense": payee=line; break
    purpose=labelled_value(lines,[r"^(?:purpose|payment for|payment note|description|note|remarks|paid for|particulars|for)\b\s*[:|-]?\s*"])
    method=None
    for pattern,value in [(r"\bup[i1l](?=\b|transaction|id|payment)|\bphonepe\b|\bpaytm\b|google pay|\bgpay\b","UPI"),(r"credit\s*card","Credit Card"),(r"debit\s*card","Debit Card"),(r"\b(?:neft|imps|rtgs|bank transfer)\b","Bank Transfer"),(r"\b(?:cash paid|paid in cash|cash payment|payment method\s*:?\s*cash)\b","Cash")]:
        if re.search(pattern,clean,re.I): method=value;break
    # Do not retain or return the full receipt text (which may contain financial identifiers).
    return {"amount":amount,"amount_ambiguous":ambiguous,"payee":payee,"title":(purpose or payee)[:120],"description":purpose[:1000],"type":kind,"date":parse_date(clean),"payment_method":method}

CATEGORY_KEYWORDS={
 "Food":r"food|restaurant|cafe|coffee|grocery|grocer|supermarket|swiggy|zomato|blinkit|zepto|pizza|dinner|lunch|meal|bakery|dmart|mart\b",
 "Shopping":r"amazon|flipkart|myntra|ajio|shopping|clothing|apparel|fashion|shoes|electronics|retail",
 "Transport":r"uber|ola\b|rapido|metro\b|fuel|petrol|diesel|parking|taxi|railway|irctc|bus\b",
 "Housing":r"\brent\b|apartment|housing|property|landlord",
 "Utilities":r"electricity|recharge|jio\b|airtel|broadband|water bill|internet|gas bill|utility",
 "Entertainment":r"movie|cinema|netflix|spotify|concert|theatre|theater|hotstar",
 "Health":r"pharmacy|hospital|medical|clinic|doctor|medicine|diagnostic",
 "Salary":r"salary|payroll|wages",
 "Freelance":r"freelance|consulting|client payment",
}
def category_for(user, kind, text, payee=""):
    from .models import Category,Transaction
    cats=list(Category.objects.filter(user=user,type=kind))
    # Prefer an existing confirmed category for the same merchant, when available.
    if payee:
        old=Transaction.objects.filter(user=user,type=kind,payee__iexact=payee).exclude(category__name__iexact="Uncategorized").select_related("category").first()
        if old: return old.category
    for cat in cats:
        if cat.name.casefold() not in ("other","other income","uncategorized") and re.search(r"(?<!\w)"+re.escape(cat.name)+r"(?!\w)",text,re.I):
            return cat
    for name,pattern in CATEGORY_KEYWORDS.items():
        if re.search(pattern,text,re.I):
            match=next((cat for cat in cats if cat.name.casefold()==name.casefold()),None)
            if match: return match
    return None

def scan_receipts(user,files):
    verify_files(files)
    deadline=time.monotonic()+40
    results=[];warnings=[];texts=[];recognized=0
    for file in files:
        try:
            txt=read_text(file,deadline)
            if not txt.strip(): raise ValueError("No readable text")
            recognized+=1; texts.append(txt)
            results.append(extract(txt))
        except FileNotFoundError:
            warnings.append("Receipt OCR is unavailable. Install the current Python requirements or configure Tesseract; receipts can still be attached manually.")
            break
        except (subprocess.TimeoutExpired,TimeoutError):
            warnings.append(f"{file.name}: recognition timed out. Enter unreadable details manually.")
        except Exception:
            warnings.append(f"{file.name}: text could not be read. Enter unreadable details manually.")
    out={}
    for field in ("amount","payee","title","description","type","date","payment_method"):
        vals=list(dict.fromkeys(r[field] for r in results if r.get(field)))
        if len(vals)==1: out[field]=vals[0]
        elif len(vals)>1:
            warnings.append(f"Receipts disagree on {field.replace('_',' ')}. Review and enter the correct value.")
    if any(r["amount_ambiguous"] for r in results):
        out.pop("amount",None); warnings.append("More than one possible total detected. Enter the correct transaction amount.")
    if not out.get("amount"): warnings.append("No reliable amount found. Enter the amount before saving.")
    if not out.get("type"): warnings.append("Transaction direction unclear; expense is the default. Choose Income if appropriate.")
    if not out.get("payee"): warnings.append("Payee not identified; add a name if known.")
    kind=out.get("type","expense")
    cat=category_for(user,kind," ".join(texts)+" "+out.get("title",""),out.get("payee",""))
    if cat: out["category"]=cat.pk; out["category_name"]=cat.name
    elif recognized: warnings.append("Category not identified; Uncategorized will be used unless you select one.")
    if recognized and not out.get("date"): warnings.append("Date not identified; review the default date before saving.")
    from .account_recognition import suggest_account
    suggestion,account_warnings=suggest_account(user,texts,kind,out.get("payment_method"))
    out.update(suggestion); warnings.extend(account_warnings)
    # Avoid silently presenting a foreign currency as the account currency.
    from .models import Profile
    configured=Profile.objects.filter(user=user).values_list("currency",flat=True).first() or "INR"
    currencies={code for code,pattern in [("USD",r"\bUSD\b|\$"),("EUR",r"\bEUR\b|€"),("GBP",r"\bGBP\b|£"),("INR",r"\bINR\b|₹|\bRs\.?\s*\d")] if re.search(pattern," ".join(texts),re.I)}
    if currencies and currencies!={configured}:
        warnings.append("Receipt currency may differ from your profile currency. Verify the amount; no currency conversion is performed.")
    return {"fields":out,"warnings":list(dict.fromkeys(warnings)),"recognized":recognized,"files":len(files)}
