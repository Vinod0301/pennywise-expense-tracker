"""Optional browser smoke test against local demo servers. Creates one fictional demo transaction."""
from playwright.sync_api import sync_playwright
import os,uuid
from pathlib import Path
title="Smoke test "+uuid.uuid4().hex[:8]
with sync_playwright() as p:
  browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),headless=True)
  page=browser.new_page(viewport={"width":1440,"height":1000},device_scale_factor=1)
  errors=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto(os.getenv('PENNYWISE_URL','http://127.0.0.1:5173/'))
  page.get_by_label('Email address').fill('demo@pennywise.test')
  page.get_by_label('Password',exact=True).fill('DemoPass!2026')
  page.get_by_role('button',name='Sign in',exact=True).click()
  page.get_by_text('Good to see you, Demo!').wait_for(timeout=15000)
  page.get_by_text('Spending breakdown').wait_for()
  page.wait_for_timeout(900)
  print('dashboard',page.locator('h1').inner_text(),'errors',errors)
  page.get_by_role('button',name='Transactions',exact=True).click()
  page.get_by_role('button',name='Add transaction').click()
  page.get_by_label('Title',exact=True).fill(title)
  page.get_by_label('Amount (INR)',exact=True).fill('123.45')
  page.get_by_role('dialog').get_by_label('Category',exact=True).select_option(label='Food')
  page.get_by_role('combobox',name='Account / payment source',exact=True).fill('Cash')
  page.get_by_role('button',name='Add transaction',exact=True).last.click()
  page.get_by_text('Transaction added.').wait_for()
  page.get_by_text(title,exact=True).wait_for()
  page.get_by_role('button',name='Toggle theme').click()
  assert page.locator('html').get_attribute('data-theme')=='dark'
  page.get_by_role('button',name='Analytics',exact=True).click()
  page.get_by_text('Payment method breakdown').wait_for()
  page.wait_for_timeout(400)
  page.get_by_role('button',name='Reports',exact=True).click()
  with page.expect_download() as dl:
    page.get_by_role('button',name='Download PDF').click()
  print('download',dl.value.suggested_filename)
  page.set_viewport_size({'width':390,'height':844})
  page.get_by_role('button',name='Open menu').click()
  page.get_by_role('button',name='Dashboard',exact=True).click()
  page.wait_for_timeout(400)
  print('UI checks OK, JS errors:',errors)
  assert not errors,errors
  browser.close()
