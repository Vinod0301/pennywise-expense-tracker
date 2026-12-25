"""Reports regression: real downloads, object-URL failure, malformed responses and recovery."""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"),headless=True)
    page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
    errors=[];downloads=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("download",lambda d:downloads.append(d.suggested_filename))
    page.goto(os.getenv("PENNYWISE_URL","http://127.0.0.1:5173/"))
    page.get_by_label("Email address").fill("demo@pennywise.test")
    page.get_by_label("Password",exact=True).fill("DemoPass!2026")
    page.get_by_role("button",name="Sign in",exact=True).click()
    page.get_by_text("Good to see you, Demo!").wait_for(timeout=15000)
    page.get_by_role("button",name="Reports",exact=True).click()

    def verify(kind,signature):
        with page.expect_download() as info:
            page.get_by_role("button",name="Download "+kind.upper(),exact=True).click()
        d=info.value
        assert d.failure() is None,d.failure()
        data=Path(d.path()).read_bytes()
        assert d.suggested_filename.endswith("."+kind),d.suggested_filename
        assert data.startswith(signature),(kind,data[:10])
        page.get_by_text(kind.upper()+" report download started.").wait_for()
        assert page.get_by_role("alert").count()==0
        print(kind, len(data), "bytes verified")

    verify("pdf", b"%PDF-")
    verify("csv", b"\xef\xbb\xbfDate,Title,")
    verify("xlsx", b"PK\x03\x04")

    # Recreate the browser-side failure reported by the user.
    page.evaluate("""() => {
      window.originalObjectURL=URL.createObjectURL;
      URL.createObjectURL=()=>{throw new TypeError("Failed to execute 'createObjectURL' on 'URL': Overload resolution failed.")};
    }""")
    verify("pdf",b"%PDF-")
    page.evaluate("() => { URL.createObjectURL=window.originalObjectURL; }")
    assert len(downloads)==4,downloads
    print("Object-URL fallback completed exactly one PDF download")

    # A success status with an error page/empty file is not a valid download.
    url="**/api/reports/**"
    for status,content_type,body,message in [
        (200,"application/json",'{"detail":"Test report unavailable"}',"Test report unavailable"),
        (200,"text/html","<html>Oops</html>","The server returned a page or message instead of a file"),
        (204,"application/pdf","","The server did not return a file"),
        (200,"application/pdf","","The server returned an empty file"),
        (200,"application/pdf","not a pdf","The downloaded report is not a valid PDF file"),
    ]:
        handler=lambda route:route.fulfill(status=status,content_type=content_type,body=body)
        page.route(url,handler)
        page.get_by_role("button",name="Download PDF",exact=True).click()
        page.get_by_role("alert").get_by_text(message,exact=False).wait_for()
        page.unroute(url,handler)
    assert len(downloads)==4,downloads
    verify("pdf",b"%PDF-")
    page.get_by_role("button",name="Transactions",exact=True).click()
    page.get_by_role("button",name="Import CSV",exact=True).click()
    with page.expect_download() as info:
        page.get_by_role("button",name="Download sample CSV",exact=True).click()
    assert info.value.suggested_filename=="bank-statement-template.csv"
    assert Path(info.value.path()).read_bytes().startswith(b"date,title,type,amount,")
    assert not errors,errors
    print("Malformed response rejection, retry and CSV template passed; JavaScript errors:",errors)
    browser.close()
