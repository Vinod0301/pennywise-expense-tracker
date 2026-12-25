const BASE=(import.meta.env.VITE_API_URL||'/api').replace(/\/$/,'')
let tokens=JSON.parse(sessionStorage.getItem('pennywise-auth')||'null'), refreshing=null
export function setTokens(data){tokens=data; if(data) sessionStorage.setItem('pennywise-auth',JSON.stringify(data));else sessionStorage.removeItem('pennywise-auth')}
export const hasSession=()=>!!tokens
export const getRefresh=()=>tokens?.refresh
export function errorText(data){if(typeof data==='string')return data; if(Array.isArray(data))return data.map(errorText).join('; ');if(data&&typeof data==='object')return Object.entries(data).map(([k,v])=>k==='detail'||k==='non_field_errors'?errorText(v):k+': '+errorText(v)).join('; ');return 'Something went wrong.'}
async function refresh(){
 if(!tokens?.refresh)throw Error('Please sign in again.')
 if(!refreshing)refreshing=(async()=>{const r=await fetch(BASE+'/auth/refresh/',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({refresh:tokens.refresh})});if(!r.ok){setTokens(null);window.dispatchEvent(new Event('pennywise-expired'));throw Error('Session expired. Please sign in again.')}const fresh=await r.json();setTokens({...tokens,...fresh})})().finally(()=>refreshing=null)
 return refreshing
}
export async function api(path,{method='GET',body,publicRequest=false,blob=false}={},retry=true){
 const sentToken=tokens?.access
 const headers={};if(!publicRequest&&sentToken)headers.Authorization='Bearer '+sentToken
 if(body&&!(body instanceof FormData))headers['Content-Type']='application/json'
 const r=await fetch(BASE+path,{method,headers,body:body?(body instanceof FormData?body:JSON.stringify(body)):undefined})
 if(r.status===401&&!publicRequest&&retry&&tokens?.refresh){if(sentToken===tokens.access)await refresh();return api(path,{method,body,publicRequest,blob},false)}
 if(!r.ok){let data;try{data=await r.json()}catch{data={detail:'Request failed ('+r.status+').'}}const e=Error(data.detail?errorText(data.detail):errorText(data));e.data=data;throw e}
 if(blob){
  if(r.status===204)throw Error('The server did not return a file. Please try again.')
  // Read the authenticated response as binary and construct a native browser Blob.
  // JSON/HTML or an empty success response must never reach createObjectURL.
  const type=(r.headers.get('content-type')||'').split(';')[0].trim().toLowerCase()
  if(type.includes('json')||type==='text/html'||type==='application/xhtml+xml'){
   let message='The server returned a page or message instead of a file. Please sign in again and retry.'
   if(type.includes('json')){try{const data=await r.json();if(data.detail)message=errorText(data.detail)}catch{}}
   throw Error(message)
  }
  const bytes=await r.arrayBuffer()
  if(!bytes.byteLength)throw Error('The server returned an empty file. Please try again.')
  return new Blob([bytes],{type:type||'application/octet-stream'})
 }
 if(r.status===204)return null
 return await r.json()
}
export const query=(params)=>{const x=new URLSearchParams(Object.entries(params).filter(([,v])=>v!==''&&v!=null));return x.size?'?'+x:''}
function dataUrl(file){
 return new Promise((resolve,reject)=>{
  const reader=new FileReader()
  reader.onload=()=>typeof reader.result==='string'?resolve(reader.result):reject(Error('Could not read the downloaded file.'))
  reader.onerror=()=>reject(Error('Could not read the downloaded file.'))
  reader.onabort=()=>reject(Error('The file download was interrupted.'))
  reader.readAsDataURL(file)
 })
}
export async function download(file,name){
 if(!(file instanceof Blob)||!file.size)throw Error('The server did not return a valid file. Please try again.')
 let url,objectUrl=false
 try{
  url=URL.createObjectURL(file)
  objectUrl=true
 }catch{
  // Some browsers/extensions reject object URLs even for a valid Blob.
  // A data URL is a safe alternative for small, already validated files.
  if(file.size>25*1024*1024)throw Error('Your browser could not prepare this large file. Try a shorter date range or another browser.')
  url=await dataUrl(file)
 }
 const link=document.createElement('a')
 link.href=url;link.download=name;link.style.display='none'
 document.body.appendChild(link)
 try{link.click()}finally{
  link.remove()
  if(objectUrl)setTimeout(()=>URL.revokeObjectURL(url),30000)
 }
}
const REPORT_TYPES={pdf:'application/pdf',csv:'text/csv',xlsx:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}
export async function downloadReport(path,kind,name){
 const expected=REPORT_TYPES[kind]
 if(!expected)throw Error('Unknown report format.')
 const file=await api(path,{blob:true})
 if(!(file instanceof Blob)||!file.size)throw Error('The server did not return a valid report.')
 // Check the declared MIME type and binary signatures; never save an error page as a report.
 if(file.type!==expected&&file.type!=='application/octet-stream')throw Error('The server returned the wrong report format. Please try again.')
 if(kind==='pdf'||kind==='xlsx'){
  const bytes=new Uint8Array(await file.slice(0,5).arrayBuffer())
  const valid=kind==='pdf'?String.fromCharCode(...bytes)==='%PDF-':bytes[0]===0x50&&bytes[1]===0x4b&&bytes[2]===0x03&&bytes[3]===0x04
  if(!valid)throw Error('The downloaded report is not a valid '+kind.toUpperCase()+' file.')
 }
 if(kind==='csv'&&file.type!==expected)throw Error('The server returned the wrong CSV format.')
 await download(file.type===expected?file:new Blob([file],{type:expected}),name)
}
