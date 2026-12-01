#!/usr/bin/env python3
"""Loopback-only blind review UI for representative-book probability audits."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import inspect
import json
import math
import os
import secrets
import socket
import stat
import tempfile
import time
import webbrowser
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from functools import partial, wraps
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from build_representative_book_development_audit_inventory import (
    INPUT_FILES, build_inventory, build_inventory_with_feasibility, private_file,
    read_private, reference_resource_evidence,
)
from verify_representative_book_development_probability_authorization import (
    qualified_staff, verify_probability_authorization,
)
from build_representative_book_probability_audit import (
    first_pass_roster_seal,
    make_design,
    validate_design,
)
from freeze_representative_book_experiment import build_probability_audit_preoutput_certificate
from representative_book_annotation_contract import VALID_POS
from prepare_representative_book_development_calibration import prepare_package
from verify_representative_book_development_calibration_authorization import verify_authorization
from representative_book_probability_audit_contract import (
    AUDIT_ACTIONS,
    AUDIT_HARNESS_FILES,
    DEVELOPMENT_REGENERATION_INPUTS,
    development_package_bundles,
    development_package_path,
    development_producer_binding,
    digest,
    human_reliability_summary,
    human_response_key,
    read_development_source_bundles,
    resolved_human_labels,
    sha,
    validate_certificate,
    validate_development_regeneration_selection,
    validate_calibration_evidence,
    validate_frame,
    validate_frame_source_bundles,
    validate_human_label_log,
)
from run_representative_book_checkpoint_exports import (
    CONFIRMATORY_ANALYSIS_RULES,
    CONFIRMATORY_RESERVATION_INVENTORY,
    checkpoint_harness_evidence,
    validate_probability_audit_execution_certificate,
)


HTML = """<!doctype html>
<meta charset="utf-8">
<title>LeafReader representative-book audit</title>
<style>
body{font:16px system-ui,sans-serif;max-width:860px;margin:32px auto;padding:0 20px;line-height:1.5}
.token{font-size:28px;font-weight:700}.context{white-space:pre-wrap;padding:16px;background:#f4f4f4;border-radius:8px}
.context mark{background:#ffe28a;border-radius:2px;padding:0 2px}
label{display:block;margin:12px 0}input,select,button{font:inherit;padding:8px}button{margin:8px 8px 0 0}
#status{margin:16px 0;font-weight:600}#progress{margin:8px 0}.muted{opacity:.7}
fieldset{margin:12px 0;padding:12px;border:1px solid #aaa;border-radius:8px}
fieldset label{display:inline-block;margin-right:16px}button:focus-visible,input:focus-visible,select:focus-visible{outline:3px solid #416aa1}
</style>
<h1>Representative-book blind review</h1>
<details id="tutorial">
  <summary>Instructions and calibration</summary>
  <p>Register your reviewer ID and declared language competence. Read the coarse POS ontology before acknowledging it. Start with diagnostic calibration items, using the context and target token to assign lemma and POS without machine suggestions.</p>
  <p>Coarse POS options are noun (including proper names), verb (including auxiliaries), adjective, adverb, pronoun, determiner, preposition, conjunction, interjection, particle, and other (eligible tokens outside those categories). Choose the token's grammatical function in context. Use cannot judge when uncertain and give a reason.</p>
  <p>After an authorized operator compares diagnostic responses with the private known-reference key, they record the qualification with the server's <code>--qualify-reviewer</code> options. Only a recorded passing qualification permits probability or adjudication work in that language. Independent second review begins after the first-pass roster is sealed.</p>
  <p>Use Alt+Enter to approve, Alt+I for an invalid token, Alt+J for cannot judge, and Escape to pause. Pausing, leaving the page, or hiding the tab stops timing. Returning to the tab requires an explicit Resume.</p>
</details>
<section id="setup">
  <label>Reviewer ID <input id="reviewer" autocomplete="off" required></label>
  <fieldset><legend>Declared language competence</legend>
    <label><input type="checkbox" id="en"> English</label>
    <label><input type="checkbox" id="de"> German</label>
    <label><input type="checkbox" id="ontology"> I have read the coarse POS ontology</label>
  </fieldset>
  <button id="register">Register reviewer</button>
  <label>Queue <select id="queue"><option value="diagnostic">Diagnostic calibration</option><option value="probability">Probability review</option><option value="adjudication">Adjudication</option></select></label>
  <label>Pass <select id="pass"><option value="first">First</option><option value="second">Independent second</option></select></label>
</section>
<div id="status" role="status" aria-live="polite">Register or enter your existing reviewer ID to begin.</div>
<div id="progress" class="muted" aria-live="polite"></div>
<button id="resume">Start / Resume review</button><button id="pause" hidden>Pause review (Esc)</button>
<main hidden>
  <div class="muted" id="meta"></div><div class="muted" id="prior"></div><div class="token" id="surface"></div><div class="context" id="context"></div>
  <label>Lemma / base form <input id="lemma" autocomplete="off"></label>
  <label>Coarse POS <select id="pos"></select></label>
  <label>Reason (required for invalid/cannot judge) <input id="reason" autocomplete="off"></label>
  <button data-action="approve">Approve lemma/POS (Alt+Enter)</button><button data-action="invalid">Invalid token/source (Alt+I)</button>
  <button data-action="cannotJudge">Cannot judge (Alt+J)</button>
</main>
<script>
const qs=new URLSearchParams(location.search);
const field=id=>document.getElementById(id);
const main=document.querySelector('main');
const status=field('status');
field('reviewer').value=qs.get('reviewer')||'';
field('queue').value=['diagnostic','probability','adjudication'].includes(qs.get('queue'))?qs.get('queue'):'probability';
field('pass').value=qs.get('pass')==='second'?'second':'first';
let phase='paused',item=null,assignmentID=null,reviewer='',queue='',passName='',operations=Promise.resolve();

async function api(path,body){
  const response=await fetch(path,{method:body?'POST':'GET',headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined,cache:'no-store'});
  const value=await response.json();
  if(!response.ok)throw new Error(value.error||response.statusText);
  return value;
}
function render(){
  const active=phase==='active';
  main.hidden=!active||!item;
  field('setup').hidden=active;
  field('resume').hidden=active;
  field('pause').hidden=!active;
  field('resume').disabled=phase==='loading';
}
function schedule(operation){
  operations=operations.then(operation,operation).catch(async error=>{
    await stopReview(error.message);
  });
}
function highlight(context,surface){
  const target=field('context');
  target.replaceChildren();
  const first=context.indexOf(surface);
  if(!surface||first<0||context.indexOf(surface,first+surface.length)!==-1){
    target.textContent=context;
    target.setAttribute('aria-label','Context. Target token shown above.');
    return;
  }
  target.removeAttribute('aria-label');
  const mark=document.createElement('mark');
  mark.textContent=surface;
  target.append(document.createTextNode(context.slice(0,first)),mark,document.createTextNode(context.slice(first+surface.length)));
}
function showItem(result){
  item=result.item;
  assignmentID=result.assignmentID||null;
  status.textContent=result.statusMessage;
  const progress=result.progress;
  field('progress').textContent=progress?`${progress.completed} of ${progress.total} completed · ${progress.remaining} remaining`:'';
  if(!item)return;
  field('meta').textContent=`${item.language.toUpperCase()} · ${queue==='adjudication'?'adjudication':passName+' pass'}`;
  field('prior').textContent=result.firstAnswer?`First: ${JSON.stringify(result.firstAnswer)} · Second: ${JSON.stringify(result.secondAnswer)}`:'';
  field('surface').textContent=item.surface;
  highlight(item.context,item.surface);
  const pos=field('pos');
  pos.replaceChildren(new Option('Select…',''),...result.allowedPOS.map(value=>new Option(value,value)));
}
function nextPath(){
  const id=encodeURIComponent(reviewer);
  return queue==='adjudication'?`/api/adjudication-next?reviewer=${id}`:`/api/next?reviewer=${id}&queue=${queue}&pass=${passName}`;
}
function assignedFirstPass(){return queue==='probability'&&passName==='first';}
function nextReview(resumeSession=false){
  if(assignedFirstPass())return api('/api/first-pass/claim',{reviewerID:reviewer,resume:resumeSession});
  return api(nextPath());
}
function clearAnswer(){
  field('lemma').value='';field('reason').value='';field('pos').value='';
}
async function stopReview(message){
  const pausedAssignment=assignmentID;
  phase='paused';item=null;assignmentID=null;clearAnswer();render();
  try{
    if(reviewer&&(!assignedFirstPass()||pausedAssignment))await api('/api/session',{reviewerID:reviewer,action:'pause',...(assignedFirstPass()?{assignmentID:pausedAssignment}:{})});
  }catch(error){message=`${message} · Unable to pause timer: ${error.message}`;}
  status.textContent=message;
}
async function resume(){
  if(phase==='active'||phase==='loading'||document.hidden)return;
  reviewer=field('reviewer').value.trim();
  queue=field('queue').value;
  passName=queue==='diagnostic'?'first':field('pass').value;
  if(!reviewer){status.textContent='Enter your reviewer ID first.';return;}
  phase='loading';render();
  const result=await nextReview(true);
  showItem(result);
  if(!item){await stopReview(result.statusMessage);return;}
  if(document.hidden){await stopReview('Tab hidden. Select Resume when you return.');return;}
  if(!assignedFirstPass())await api('/api/session',{reviewerID:reviewer,action:'start'});
  if(document.hidden){await stopReview('Tab hidden. Select Resume when you return.');return;}
  phase='active';render();
  const url=new URL(location.href);
  url.searchParams.set('reviewer',reviewer);
  url.searchParams.set('queue',queue);
  url.searchParams.set('pass',passName);
  history.replaceState(null,'',url);
  field('lemma').focus();
}
async function submit(action){
  if(phase!=='active'||!item||document.hidden)return;
  phase='loading';render();
  const body={reviewerID:reviewer,itemID:item.itemID,action,lemma:field('lemma').value,pos:field('pos').value,reason:field('reason').value};
  let result;
  if(queue==='adjudication')await api('/api/adjudicate',body);
  else {
    const accepted=await api('/api/submit',{...body,queue,pass:passName,...(assignedFirstPass()?{assignmentID}:{})});
    if(assignedFirstPass())result=accepted.next||{item:null,statusMessage:'Answer saved. Select Resume to continue.'};
  }
  item=null;assignmentID=null;clearAnswer();
  if(!result&&document.hidden){await stopReview('Tab hidden. Select Resume when you return.');return;}
  if(!result)result=await nextReview();
  showItem(result);
  if(!item||document.hidden){await stopReview(document.hidden?'Tab hidden. Select Resume when you return.':result.statusMessage);return;}
  phase='active';render();field('lemma').focus();
}
function queueSubmission(action){
  const selectedItem=item?.itemID;
  schedule(()=>selectedItem===item?.itemID?submit(action):undefined);
}
setInterval(()=>{
  if(phase!=='active'||document.hidden||!assignmentID)return;
  const selectedAssignment=assignmentID;
  schedule(async()=>{
    if(phase==='active'&&!document.hidden&&assignmentID===selectedAssignment){
      await api('/api/first-pass/renew',{reviewerID:reviewer,assignmentID:selectedAssignment});
    }
  });
},15000);
field('register').onclick=()=>schedule(async()=>{
  const id=field('reviewer').value.trim();
  const languages=['en','de'].filter(language=>field(language).checked);
  const result=await api('/api/reviewer',{reviewerID:id,languages,ontologyAcknowledged:field('ontology').checked});
  status.textContent=`Reviewer ${result.reviewerID} registered. Begin diagnostic calibration or select your qualified queue.`;
});
field('resume').onclick=()=>schedule(resume);
field('pause').onclick=()=>schedule(()=>stopReview('Paused. Select Resume to continue.'));
document.querySelectorAll('button[data-action]').forEach(button=>button.onclick=()=>queueSubmission(button.dataset.action));
document.addEventListener('keydown',event=>{
  if(phase!=='active')return;
  let action=null;
  if(event.key==='Escape')action='pause';
  if(event.altKey&&!event.ctrlKey&&!event.metaKey){
    if(event.key==='Enter')action='approve';
    if(event.key.toLowerCase()==='i')action='invalid';
    if(event.key.toLowerCase()==='j')action='cannotJudge';
  }
  if(action){event.preventDefault();if(action==='pause')schedule(()=>stopReview('Paused. Select Resume to continue.'));else queueSubmission(action);}
});
document.addEventListener('visibilitychange',()=>{
  if(document.hidden&&reviewer){phase='paused';render();schedule(()=>stopReview('Tab hidden. Select Resume when you return.'));}
});
window.addEventListener('pagehide',()=>{
  if(reviewer&&(!assignedFirstPass()||assignmentID))navigator.sendBeacon('/api/session',new Blob([JSON.stringify({reviewerID:reviewer,action:'pause',...(assignedFirstPass()?{assignmentID}:{})})],{type:'application/json'}));
});
render();
</script>"""


DEVELOPMENT_PREFLIGHT_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LeafReader development audit</title>
<style>
body{font:16px/1.55 system-ui,sans-serif;max-width:700px;margin:8vh auto;padding:0 24px;color:#222}
button{font:inherit;padding:12px 20px;cursor:pointer;border:0;border-radius:8px;background:#2456a6;color:white}
button:disabled{opacity:.6;cursor:wait}button:focus-visible{outline:3px solid #d3a300;outline-offset:3px}
#status{margin:24px 0;padding:16px;background:#f3f5f8;border-radius:8px;white-space:pre-wrap}
ul{padding-left:24px}li{margin:8px 0}
#calibration{margin-top:24px}#calibration label{display:block;margin:12px 0}
#calibration input,#calibration select{font:inherit;padding:8px}#calibration input[type=checkbox]{margin-right:8px}
#calibration button{margin:8px 8px 8px 0}#calibration-context{white-space:pre-wrap;padding:16px;background:#f3f5f8}
#calibration-context mark{background:#ffe28a}#calibration-surface{font-size:24px;font-weight:bold}
#verification{margin-top:24px}#verification article{padding:16px;border:1px solid #bbb;border-radius:8px;margin:16px 0}
#verification article p{white-space:pre-wrap}#verification label{display:block;margin:12px 0}
#verification select,#verification textarea{font:inherit;padding:8px;max-width:100%;box-sizing:border-box}
#verification textarea{display:block;width:100%;min-height:76px}
#freeze{margin-top:24px}#freeze label{display:block;margin:12px 0}
#freeze input[type=number],#freeze textarea{font:inherit;padding:8px;max-width:100%;box-sizing:border-box}
#freeze textarea{display:block;width:100%;min-height:80px}
#freeze-procedures{white-space:pre-wrap;background:#f3f5f8;padding:16px;border-radius:8px}
#freeze button{margin:8px 8px 8px 0}
#probability-review{margin-top:24px}#probability-review label{display:block;margin:12px 0}
#probability-review input,#probability-review select{font:inherit;padding:8px}
#probability-review button,#probability-readiness button{margin:8px 8px 8px 0}
#probability-review-context,#probability-review-comparison{white-space:pre-wrap;padding:16px;background:#f3f5f8}
#probability-review-context mark{background:#ffe28a}#probability-review-surface{font-size:24px;font-weight:bold}
</style></head><body>
<h1>Development audit</h1>
<p>Check the selected development inputs and the remaining setup requirements.</p>
<button id="start">Start Development Audit</button>
<button id="prepare" hidden>Prepare Calibration Package</button>
<div id="status" role="status" aria-live="polite">Select Start to check readiness.</div>
<ul id="gaps"></ul>
<section id="calibration" hidden>
  <h2>Guided calibration</h2>
  <p>Work independently. Read the target word in its context, then provide its lemma and coarse part of speech without machine suggestions. Do not share private text or review answers. Your judgments are saved when you submit.</p>
  <p>Coarse POS options include noun, verb, adjective, adverb, pronoun, determiner, preposition, conjunction, interjection, particle, and other. Use the word's grammatical function in context. Select Cannot judge when unsure and give a reason.</p>
  <p>During an exercise, use Option/Alt+Enter to approve, Option/Alt+I for invalid, Option/Alt+J for cannot judge, or Escape to pause.</p>
  <div id="calibration-registration" hidden>
    <label><input type="checkbox" id="calibration-ontology">I have read the coarse POS guidance.</label>
    <label><input type="checkbox" id="calibration-privacy">I understand the private review instructions and will work independently.</label>
    <label><input type="checkbox" id="calibration-proficiency">I can independently judge words and grammar in <span id="calibration-language"></span>.</label>
    <button id="calibration-register">Register and continue</button>
  </div>
  <p id="calibration-progress" role="status" aria-live="polite"></p>
  <button id="calibration-resume" hidden>Start / Resume calibration</button>
  <button id="calibration-pause" hidden>Pause calibration</button>
  <button id="calibration-retry" hidden>Retry calibration status</button>
  <div id="calibration-task" hidden>
    <p id="calibration-step"></p>
    <div id="calibration-surface"></div>
    <div id="calibration-context"></div>
    <label>Lemma / base form <input id="calibration-lemma" autocomplete="off"></label>
    <label>Coarse POS <select id="calibration-pos"></select></label>
    <label>Reason (required for invalid / cannot judge) <input id="calibration-reason" autocomplete="off"></label>
    <button data-calibration-action="approve">Approve lemma and POS</button>
    <button data-calibration-action="invalid">Invalid source or token</button>
    <button data-calibration-action="cannotJudge">Cannot judge</button>
  </div>
</section>
<section id="verification" hidden>
  <h2>Independent qualification verification</h2>
  <p>Compare each submitted response with the independent known-reference answer and rubric. Record an assessment for both scored items. A discrepancy requires a reason. Tutorial responses are shown for orientation.</p>
  <p id="verification-progress" role="status" aria-live="polite"></p>
  <p id="verification-rubric"></p>
  <div id="verification-items"></div>
  <div id="verification-submit-section" hidden>
    <label><input type="checkbox" id="verification-attested">I independently checked both scored responses against the frozen source and reference.</label>
    <button id="verification-submit">Record qualification</button>
  </div>
  <button id="verification-retry">Refresh verification queue</button>
</section>
<section id="freeze" hidden>
  <h2>Calibration budget freeze</h2>
  <p>Complete independent EN and DE qualifications, then apply the signed timing and adjudication procedures to the observed effort. Record the numeric result and your reasoning before sealing the source.</p>
  <p id="freeze-progress" role="status" aria-live="polite"></p>
  <div id="freeze-fields" hidden>
    <div id="freeze-procedures"></div>
    <label>Forecast seconds per judgment
      <input id="freeze-forecast" type="number" min="0" step="any" required></label>
    <label>Adjudication reserve in seconds
      <input id="freeze-reserve" type="number" min="0" step="1" required></label>
    <label>Rationale for applying the signed procedures
      <textarea id="freeze-rationale" maxlength="2000" required></textarea></label>
    <label><input type="checkbox" id="freeze-authority">I applied the signed timing-estimator and adjudication-reserve procedures.</label>
    <label><input type="checkbox" id="freeze-independent">The forecast and reserve were determined independently of response correctness.</label>
    <button id="freeze-submit">Freeze budget and prepare review state</button>
  </div>
  <button id="freeze-refresh">Refresh calibration readiness</button>
</section>
<section id="probability-readiness" hidden>
  <h2>Probability review readiness</h2>
  <pre id="probability-readiness-status" style="white-space:pre-wrap" role="status" aria-live="polite"></pre>
  <button id="probability-readiness-refresh">Refresh probability readiness</button>
  <button id="probability-operator-action" hidden></button>
</section>
<section id="probability-review" hidden>
  <h2>Guided probability review</h2>
  <p>Work independently from the displayed context. Second reviewers remain blind to first-pass answers. Adjudicators see only the two conflicting human answers that require resolution.</p>
  <p id="probability-review-status" role="status" aria-live="polite"></p>
  <button id="probability-review-resume" hidden>Start / Resume review</button>
  <button id="probability-review-pause" hidden>Pause review</button>
  <button id="probability-review-retry" hidden>Refresh review status</button>
  <div id="probability-review-task" hidden>
    <p id="probability-review-step"></p>
    <div id="probability-review-surface"></div>
    <div id="probability-review-context"></div>
    <pre id="probability-review-comparison" hidden></pre>
    <label>Lemma / base form <input id="probability-review-lemma" autocomplete="off"></label>
    <label>Coarse POS <select id="probability-review-pos"></select></label>
    <label>Reason (required for invalid / cannot judge) <input id="probability-review-reason" autocomplete="off"></label>
    <button data-probability-action="approve">Approve lemma and POS</button>
    <button data-probability-action="invalid">Invalid source or token</button>
    <button data-probability-action="cannotJudge">Cannot judge</button>
  </div>
</section>
<script>
const campaignEnabled=__CAMPAIGN_ENABLED__;
const actionToken='__ACTION_TOKEN__';
const invitation=new URLSearchParams(location.hash.slice(1)).get('session');
if(invitation){sessionStorage.setItem('developmentActorSession',invitation);history.replaceState(null,'',location.pathname+location.search);}
const actorToken=sessionStorage.getItem('developmentActorSession');
const actorHeader=actorToken?{'Authorization':`Bearer ${actorToken}`} : {};
const button=document.getElementById('start');
const prepare=document.getElementById('prepare');
const status=document.getElementById('status');
const gaps=document.getElementById('gaps');
const calibration=document.getElementById('calibration');
const element=id=>document.getElementById(id);
let calibrationItem=null;
let calibrationBusy=false;
let calibrationLanguage=null;
let verificationTask=null;
let verificationBusy=false;
let freezeProposal=null;
let freezeBusy=false;
let probabilityReadiness=null;
let probabilityItem=null;
let probabilityAssignmentID=null;
let probabilityBusy=false;
let probabilityRenewal=null;
let probabilityRole=null;
async function calibrationAPI(path,body){
  const response=await fetch(path,{method:body?'POST':'GET',headers:{...actorHeader,'Content-Type':'application/json'},
    body:body?JSON.stringify(body):undefined,cache:'no-store'});
  const result=await response.json();
  if(!response.ok)throw new Error(result.error||'Calibration request failed');
  return result;
}
function highlightCalibration(context,surface,location,length,target=element('calibration-context')){
  target.replaceChildren();
  if(!surface||!Number.isSafeInteger(location)||!Number.isSafeInteger(length)||
     location<0||length<=0||location+length>context.length||
     context.slice(location,location+length)!==surface){
    target.textContent=context;return;
  }
  const mark=document.createElement('mark');mark.textContent=surface;
  target.append(document.createTextNode(context.slice(0,location)),mark,
    document.createTextNode(context.slice(location+length)));
}
function verificationLine(parent,label,value){
  const line=document.createElement('p');
  const strong=document.createElement('strong');strong.textContent=label+' ';
  line.append(strong,document.createTextNode(value||'—'));parent.append(line);
}
function showVerificationItem(item){
  const article=document.createElement('article');
  verificationLine(article,item.step==='tutorial'?'Tutorial':'Scored calibration',item.itemID);
  verificationLine(article,'Target',item.source.surface);
  const context=document.createElement('p');
  highlightCalibration(item.source.context,item.source.surface,
    item.source.contextUtf16Location,item.source.contextUtf16Length,context);
  article.append(context);
  verificationLine(article,'Submitted',JSON.stringify(item.submitted));
  verificationLine(article,'Independent reference',`${item.reference.lemma} · ${item.reference.pos}`);
  if(item.step==='scoredCalibration'){
    const assessmentLabel=document.createElement('label');assessmentLabel.textContent='Assessment';
    const select=document.createElement('select');select.dataset.itemId=item.itemID;
    select.replaceChildren(new Option('Select assessment…',''),new Option('Acceptable','acceptable'),
      new Option('Not acceptable','notAcceptable'),new Option('Unable to assess','unableToAssess'));
    assessmentLabel.append(select);article.append(assessmentLabel);
    const reasonLabel=document.createElement('label');reasonLabel.textContent='Reason for discrepancy or non-acceptance';
    const reason=document.createElement('textarea');reason.dataset.reasonFor=item.itemID;
    reasonLabel.append(reason);article.append(reasonLabel);
  }
  return article;
}
async function loadVerification(){
  const state=await calibrationAPI('/api/development-calibration/verify-next');
  verificationTask=state.stage==='verify'?state:null;
  element('verification-items').replaceChildren();
  element('verification-submit-section').hidden=!verificationTask;
  element('verification-rubric').textContent='';
  if(!verificationTask){
    element('verification-progress').textContent=state.remainingReviewers===0
      ? 'All registered reviewer qualifications have been recorded.'
      : 'Waiting for completed reviewer diagnostics. Select Refresh to check again.';
    return;
  }
  element('verification-progress').textContent=`Reviewer ${state.reviewerID} · ${state.language.toUpperCase()}`;
  element('verification-rubric').textContent=`Independent rubric · ${state.rubric}`;
  element('verification-items').append(...state.items.map(showVerificationItem));
  element('verification-attested').checked=false;
}
async function verificationAction(work){
  if(verificationBusy)return;
  verificationBusy=true;
  element('verification-submit').disabled=true;
  element('verification-retry').disabled=true;
  try{await work();}
  catch(error){element('verification-progress').textContent=error.message;}
  finally{
    verificationBusy=false;
    element('verification-submit').disabled=false;
    element('verification-retry').disabled=false;
  }
}
element('verification-retry').addEventListener('click',()=>verificationAction(loadVerification));
element('verification-submit').addEventListener('click',()=>verificationAction(async()=>{
  if(!verificationTask||!element('verification-attested').checked){
    throw new Error('Independent verification attestation is required.');
  }
  const decisions=verificationTask.items.filter(item=>item.step==='scoredCalibration').map(item=>({
    itemID:item.itemID,submissionSHA256:item.submissionSHA256,
    referenceItemSHA256:item.referenceItemSHA256,
    assessment:[...element('verification-items').querySelectorAll('select')]
      .find(select=>select.dataset.itemId===item.itemID).value,
    reason:[...element('verification-items').querySelectorAll('textarea')]
      .find(textarea=>textarea.dataset.reasonFor===item.itemID).value.trim(),
  }));
  if(decisions.some(decision=>!decision.assessment)){
    throw new Error('Assess both scored responses.');
  }
  if(decisions.some(decision=>{
    const item=verificationTask.items.find(entry=>entry.itemID===decision.itemID);
    const matching=item.submitted.action==='approve'&&
      item.submitted.lemma===item.reference.lemma&&item.submitted.pos===item.reference.pos;
    return (decision.assessment!=='acceptable'||!matching)&&!decision.reason;
  })){
    throw new Error('Explain each non-acceptance or discrepancy from the reference.');
  }
  await calibrationAPI('/api/development-calibration/qualify',{
    reviewerID:verificationTask.reviewerID,language:verificationTask.language,
    rubricSHA256:verificationTask.rubricSHA256,
    referenceFileSHA256:verificationTask.referenceFileSHA256,decisions,attested:true,
  });
  await loadVerification();
}));
async function loadFreezeProposal(){
  const proposal=await calibrationAPI('/api/development-calibration/freeze');
  freezeProposal=proposal;
  element('freeze-fields').hidden=proposal.frozen;
  if(proposal.frozen){
    element('freeze-progress').textContent=`Frozen review state prepared. Design ${proposal.frozenAuditDesignSHA256}. Evidence ${proposal.calibrationEvidenceSHA256}.`;
    return;
  }
  const recovery=proposal.stage==='freezeRecoveryRequired';
  element('freeze-progress').textContent=`${recovery?'Freeze partially committed. Re-enter the exact original values to complete recovery.':'Ready for operator freeze.'}\n`+
    `${proposal.reviewerCount} qualified reviewers · ${proposal.qualifiedLanguages.join('/').toUpperCase()} · ${proposal.diagnosticJudgments} calibration judgments · ${proposal.observedPersonSeconds} observed person-seconds.\n`+
    `Source ${proposal.sourceJournalSHA256}. Proposal ${proposal.proposalSHA256}.`;
  element('freeze-procedures').textContent=`Signed timing estimator procedure\n${proposal.timingEstimatorProcedure}\n\nSigned adjudication reserve procedure\n${proposal.adjudicationReserveProcedure}\n\nTime cap ${5400} active-person seconds.`;
}
async function freezeAction(work){
  if(freezeBusy)return;
  freezeBusy=true;
  element('freeze-submit').disabled=true;
  element('freeze-refresh').disabled=true;
  try{await work();}
  catch(error){element('freeze-progress').textContent=error.message;}
  finally{
    freezeBusy=false;
    element('freeze-submit').disabled=false;
    element('freeze-refresh').disabled=false;
  }
}
element('freeze-refresh').addEventListener('click',()=>freezeAction(loadFreezeProposal));
element('freeze-submit').addEventListener('click',()=>freezeAction(async()=>{
  if(!freezeProposal||freezeProposal.frozen)throw new Error('Refresh the calibration freeze proposal.');
  const forecast=Number(element('freeze-forecast').value);
  const reserve=Number(element('freeze-reserve').value);
  const rationale=element('freeze-rationale').value.trim();
  if(!element('freeze-forecast').value||!Number.isFinite(forecast)||forecast<=0||
     !element('freeze-reserve').value||!Number.isSafeInteger(reserve)||reserve<0||
     !rationale||!element('freeze-authority').checked||!element('freeze-independent').checked){
    throw new Error('Enter valid numeric values, a rationale, and both attestations.');
  }
  const response=await fetch('/api/development-calibration/freeze',{
    method:'POST',headers:{...actorHeader,'Content-Type':'application/json',
      'X-Development-Action':actionToken},cache:'no-store',body:JSON.stringify({
        proposalSHA256:freezeProposal.proposalSHA256,
        forecastSecondsPerJudgment:forecast,adjudicationReserveSeconds:reserve,
        rationale,procedureAuthorityAttested:true,correctnessIndependentAttested:true,
      })});
  const result=await response.json();
  if(!response.ok)throw new Error(result.error||'Calibration freeze failed');
  await loadFreezeProposal();
}));
async function loadCalibration(){
  const state=await calibrationAPI('/api/development-calibration/next');
  calibrationItem=state.item;
  element('calibration-retry').hidden=true;
  element('calibration-registration').hidden=state.stage!=='registration';
  element('calibration-resume').hidden=state.stage!=='paused';
  element('calibration-pause').hidden=state.stage!=='exercise';
  element('calibration-task').hidden=state.stage!=='exercise';
  const messages={registration:'Acknowledge the instructions to begin.',
    paused:'Calibration is paused. Select Resume when ready.',
    awaitingQualification:'Exercises complete. Wait for independent qualification verification.',
    qualified:'Independent calibration passed. Await the remaining campaign steps.',
    notQualified:'Independent calibration did not pass. Ask the operator about the next steps.',
    blocked:state.statusMessage||'The shared calibration budget has reached its limit.'};
  element('calibration-progress').textContent=`${state.completed||0} / ${state.total||3} complete. ${messages[state.stage]||'Review the next blind item.'}`;
  if(state.stage==='exercise'){
    element('calibration-step').textContent=`${state.step==='tutorial'?'Tutorial':'Scored calibration'} · Item ${state.completed+1} of ${state.total}`;
    element('calibration-surface').textContent=state.item.surface;
    highlightCalibration(state.item.context,state.item.surface,
      state.item.contextUtf16Location,state.item.contextUtf16Length);
    element('calibration-pos').replaceChildren(new Option('Select…',''),
      ...state.allowedPOS.map(pos=>new Option(pos,pos)));
    element('calibration-lemma').value='';element('calibration-reason').value='';
    element('calibration-lemma').focus();
  }
}
async function calibrationAction(path,body){
  if(calibrationBusy)return;
  calibrationBusy=true;
  try{await calibrationAPI(path,body);await loadCalibration();}
  catch(error){await calibrationFailure(error);}
  finally{calibrationBusy=false;}
}
async function calibrationFailure(error){
  if(actorToken){
    try{await calibrationAPI('/api/development-calibration/timer',{action:'pause'});}catch(_error){}
  }
  calibrationItem=null;
  element('calibration-task').hidden=true;
  element('calibration-pause').hidden=true;
  element('calibration-resume').hidden=true;
  element('calibration-retry').hidden=false;
  element('calibration-progress').textContent=error.message;
}
element('calibration-retry').addEventListener('click',async()=>{
  if(calibrationBusy)return;
  calibrationBusy=true;
  try{await loadCalibration();}
  catch(error){await calibrationFailure(error);}
  finally{calibrationBusy=false;}
});
element('calibration-register').addEventListener('click',()=>calibrationAction(
  '/api/development-calibration/register',{
    ontologyAcknowledged:element('calibration-ontology').checked,
    privacyAcknowledged:element('calibration-privacy').checked,
    languageProficiencyDeclared:element('calibration-proficiency').checked,
    proficiencyLanguage:calibrationLanguage}));
element('calibration-resume').addEventListener('click',()=>calibrationAction(
  '/api/development-calibration/timer',{action:'start'}));
element('calibration-pause').addEventListener('click',()=>calibrationAction(
  '/api/development-calibration/timer',{action:'pause'}));
document.querySelectorAll('[data-calibration-action]').forEach(button=>button.addEventListener('click',()=>{
  if(!calibrationItem)return;
  const action=button.dataset.calibrationAction;
  const lemma=element('calibration-lemma').value.trim();
  const pos=element('calibration-pos').value;
  const reason=element('calibration-reason').value.trim();
  if(action==='approve'&&(!lemma||!pos)){
    element('calibration-progress').textContent='Provide a lemma and coarse POS.';return;
  }
  if(action!=='approve'&&!reason){
    element('calibration-progress').textContent='Provide a reason for this decision.';return;
  }
  calibrationAction('/api/development-calibration/submit',{
    itemID:calibrationItem.itemID,action,lemma,pos,reason});
}));
document.addEventListener('keydown',event=>{
  if(calibration.hidden||!calibrationItem||calibrationBusy||event.isComposing)return;
  if(event.key==='Escape'){
    event.preventDefault();element('calibration-pause').click();return;
  }
  if(event.altKey&&!event.ctrlKey&&!event.metaKey){
    const action=['Enter','NumpadEnter'].includes(event.code)?'approve':
      event.code==='KeyI'?'invalid':
      event.code==='KeyJ'?'cannotJudge':null;
    if(action){
      event.preventDefault();
      document.querySelector(`[data-calibration-action="${action}"]`).click();
    }
  }
});
function pauseCalibrationOnExit(){
  if(actorToken&&!calibration.hidden){
    fetch('/api/development-calibration/timer',{method:'POST',keepalive:true,
      headers:{...actorHeader,'Content-Type':'application/json'},body:JSON.stringify({action:'pause'})}).catch(()=>{});
    calibrationItem=null;
  }
}
document.addEventListener('visibilitychange',()=>{
  if(document.hidden)pauseCalibrationOnExit();
  else if(!calibration.hidden)loadCalibration().catch(calibrationFailure);
});
window.addEventListener('pagehide',pauseCalibrationOnExit);
async function loadProbabilityReadiness(){
  const report=await calibrationAPI('/api/development-probability/readiness');
  probabilityReadiness=report;
  const lines=[report.stage,...(report.blockers||[])];
  if(report.workload){
    const w=report.workload;
    lines.push(`Registered workload: ${w.probabilityDrawSlots} draw slots, ${w.uniqueFirstPassItems} first reviews, ${w.minimumPlannedSecondReviewSlots} planned independent second reviews.`,
      `Forecast for full workload including calibration and adjudication reserve: ${Math.round(report.projectedFullWorkloadPersonSeconds)} / ${w.maximumActivePersonSeconds} active-person seconds.`,
      report.fullWorkloadFitsForecast?'Full workload fits the forecast; actual completion depends on observed effort.':'Full workload exceeds the forecast; completion may require stopping at the shared cap.',
      'Signed staffing assignments:',...report.assignments.map(row=>`${row.language.toUpperCase()} · ${row.role} · ${row.actorID}`),
      'Outcome-free precision limitations:',JSON.stringify(report.outcomeFreePrecision,null,2));
  }
  element('probability-readiness-status').textContent=lines.join('\\n');
  const next=probabilityOperatorActions[report.stage];
  const actionButton=element('probability-operator-action');
  actionButton.hidden=!next;
  if(next)actionButton.textContent=next.label;
}
function showProbabilityReadiness(){
  loadProbabilityReadiness().catch(error=>{element('probability-readiness-status').textContent=error.message;});
}
element('probability-readiness-refresh').addEventListener('click',showProbabilityReadiness);
const probabilityOperatorActions={
  regenerationRequired:{path:'/api/development-regeneration/prepare',label:'Prepare regeneration'},
  regenerationSelectionRequired:{path:'/api/development-regeneration/select',label:'Select regeneration'},
  fidelityReviewRequired:{path:'/api/development-fidelity-review/prepare',label:'Prepare fidelity review package'},
  firstPassClosureRequired:{path:'/api/development-probability/close-first-pass',label:'Close first pass'},
  terminalFreezeRequired:{path:'/api/development-probability/freeze-terminal',label:'Freeze terminal review'},
  terminalFrozen:{path:'/api/development-probability/seal',label:'Seal label output'},
  labelOutputSealed:{path:'/api/development-probability/report',label:'Publish sealed report'},
};
element('probability-operator-action').addEventListener('click',async()=>{
  const action=probabilityReadiness&&probabilityOperatorActions[probabilityReadiness.stage];
  if(!action||probabilityBusy)return;
  probabilityBusy=true;
  element('probability-operator-action').disabled=true;
  try{
    const response=await fetch(action.path,{
      method:'POST',headers:{...actorHeader,'Content-Type':'application/json',
        'X-Development-Action':actionToken},cache:'no-store',body:'{}'});
    const result=await response.json();
    if(!response.ok)throw new Error(result.error||'Probability operator action failed');
    await loadProbabilityReadiness();
  }catch(error){element('probability-readiness-status').textContent=error.message;}
  finally{probabilityBusy=false;element('probability-operator-action').disabled=false;}
});
async function probabilityAPI(path,body){
  const request={method:body===undefined?'GET':'POST',
    headers:{...actorHeader,'Content-Type':'application/json'},cache:'no-store'};
  if(body!==undefined){
    request.headers['X-Development-Action']=actionToken;
    request.body=JSON.stringify(body);
  }
  const response=await fetch('/api/development-probability/'+path,request);
  const result=await response.json();
  if(!response.ok)throw new Error(result.error||'Probability review request failed');
  return result;
}
function clearProbabilityRenewal(){
  if(probabilityRenewal!==null)clearTimeout(probabilityRenewal);
  probabilityRenewal=null;
}
function clearProbabilityTask(){
  clearProbabilityRenewal();
  probabilityItem=null;
  probabilityAssignmentID=null;
  element('probability-review-task').hidden=true;
  element('probability-review-pause').hidden=true;
}
function setProbabilityControlsDisabled(disabled){
  element('probability-review-resume').disabled=disabled;
  element('probability-review-pause').disabled=disabled;
  element('probability-review-retry').disabled=disabled;
  document.querySelectorAll('[data-probability-action]').forEach(button=>{button.disabled=disabled;});
}
async function probabilityFailure(error){
  const assignmentID=probabilityAssignmentID;
  clearProbabilityTask();
  if(actorToken&&assignmentID){
    try{await probabilityAPI('pause',{assignmentID});}catch(_error){}
  }
  element('probability-review-resume').hidden=true;
  element('probability-review-retry').hidden=false;
  element('probability-review-status').textContent=error.message;
}
function renderProbabilityStatus(state){
  clearProbabilityTask();
  const budget=Math.round(state.personSeconds)+' / '+state.personTimeCapSeconds+' active-person seconds';
  const progress=state.progress?' · '+JSON.stringify(state.progress):'';
  element('probability-review-status').textContent=state.stage+' · '+budget+progress;
  element('probability-review-resume').hidden=!state.probabilityQueueOpen;
  element('probability-review-retry').hidden=state.probabilityQueueOpen;
}
async function loadProbabilityStatus(){
  const state=await probabilityAPI('status');
  renderProbabilityStatus(state);
  return state;
}
function scheduleProbabilityRenewal(expiresEpochSeconds){
  clearProbabilityRenewal();
  if(!probabilityAssignmentID||!Number.isFinite(expiresEpochSeconds))return;
  const delay=Math.max(1000,(expiresEpochSeconds-Date.now()/1000-15)*1000);
  probabilityRenewal=setTimeout(async()=>{
    if(probabilityBusy){
      scheduleProbabilityRenewal(expiresEpochSeconds);
      return;
    }
    const assignmentID=probabilityAssignmentID;
    if(!assignmentID)return;
    try{
      const renewed=await probabilityAPI('renew',{assignmentID});
      if(probabilityAssignmentID===assignmentID)scheduleProbabilityRenewal(renewed.expiresEpochSeconds);
    }catch(error){
      if(probabilityAssignmentID===assignmentID)await probabilityFailure(error);
    }
  },delay);
}
function renderProbabilityClaim(claim){
  clearProbabilityTask();
  element('probability-review-resume').hidden=true;
  if(!claim.item){
    element('probability-review-status').textContent=claim.statusMessage||'No eligible review item is available.';
    element('probability-review-retry').hidden=false;
    return;
  }
  probabilityItem=claim.item;
  probabilityAssignmentID=claim.assignmentID;
  element('probability-review-retry').hidden=true;
  element('probability-review-task').hidden=false;
  element('probability-review-pause').hidden=false;
  const label=probabilityRole==='first'?'First-pass review':
    probabilityRole==='second'?'Independent re-review':'Adjudication';
  element('probability-review-step').textContent=label+' · '+(claim.statusMessage||'Assigned review item.');
  element('probability-review-status').textContent=claim.progress?JSON.stringify(claim.progress):'Review the assigned item.';
  element('probability-review-surface').textContent=claim.item.surface;
  highlightCalibration(claim.item.context,claim.item.surface,
    claim.item.contextUtf16Location,claim.item.contextUtf16Length,element('probability-review-context'));
  element('probability-review-pos').replaceChildren(new Option('Select…',''),
    ...(claim.allowedPOS||[]).map(pos=>new Option(pos,pos)));
  element('probability-review-lemma').value='';
  element('probability-review-reason').value='';
  const comparison=element('probability-review-comparison');
  const adjudication=probabilityRole==='adjudicator'&&claim.firstAnswer&&claim.secondAnswer;
  comparison.hidden=!adjudication;
  comparison.textContent=adjudication
    ? JSON.stringify({firstAnswer:claim.firstAnswer,secondAnswer:claim.secondAnswer},null,2)
    : '';
  element('probability-review-lemma').focus();
  scheduleProbabilityRenewal(claim.expiresEpochSeconds);
}
async function probabilityReviewAction(work){
  if(probabilityBusy)return;
  probabilityBusy=true;
  setProbabilityControlsDisabled(true);
  try{await work();}
  catch(error){await probabilityFailure(error);}
  finally{probabilityBusy=false;setProbabilityControlsDisabled(false);}
}
element('probability-review-resume').addEventListener('click',()=>probabilityReviewAction(async()=>{
  renderProbabilityClaim(await probabilityAPI('claim',{}));
}));
element('probability-review-retry').addEventListener('click',()=>probabilityReviewAction(loadProbabilityStatus));
element('probability-review-pause').addEventListener('click',()=>probabilityReviewAction(async()=>{
  if(!probabilityAssignmentID)throw new Error('No active probability assignment to pause.');
  const assignmentID=probabilityAssignmentID;
  clearProbabilityRenewal();
  await probabilityAPI('pause',{assignmentID});
  await loadProbabilityStatus();
}));
document.querySelectorAll('[data-probability-action]').forEach(button=>button.addEventListener('click',()=>probabilityReviewAction(async()=>{
  if(!probabilityItem||!probabilityAssignmentID)throw new Error('Start or resume a probability assignment first.');
  const action=button.dataset.probabilityAction;
  const lemma=element('probability-review-lemma').value.trim();
  const pos=element('probability-review-pos').value;
  const reason=element('probability-review-reason').value.trim();
  if(action==='approve'&&(!lemma||!pos))throw new Error('Provide a lemma and coarse POS.');
  if(action!=='approve'&&!reason)throw new Error('Provide a reason for this decision.');
  const assignmentID=probabilityAssignmentID;
  const itemID=probabilityItem.itemID;
  clearProbabilityRenewal();
  await probabilityAPI('submit',{assignmentID,itemID,action,lemma,pos,reason});
  renderProbabilityClaim(await probabilityAPI('claim',{}));
})));
function pauseProbabilityOnExit(){
  const assignmentID=probabilityAssignmentID;
  if(!actorToken||!assignmentID)return;
  clearProbabilityTask();
  fetch('/api/development-probability/pause',{method:'POST',keepalive:true,
    headers:{...actorHeader,'Content-Type':'application/json','X-Development-Action':actionToken},
    body:JSON.stringify({assignmentID})}).catch(()=>{});
}
document.addEventListener('visibilitychange',()=>{
  if(element('probability-review').hidden)return;
  if(document.hidden)pauseProbabilityOnExit();
  else loadProbabilityStatus().catch(probabilityFailure);
});
window.addEventListener('pagehide',pauseProbabilityOnExit);
if(campaignEnabled){
  button.hidden=true;
  const showCampaignState=(operatorAuthorized=false)=>fetch('/api/development-campaign',{cache:'no-store'})
    .then(response=>response.json())
    .then(result=>{
      if(result.actorSessionRequired&&!operatorAuthorized){
        status.textContent='Signed calibration approval is verified. Open an operator invitation to resume setup.';
        return;
      }
      button.hidden=false;
      if(result.started){button.textContent='Resume Development Audit';prepare.hidden=false;}
    })
    .catch(()=>{});
  if(actorToken){
    fetch('/api/development-session',{headers:actorHeader,cache:'no-store'})
      .then(async response=>{
        if(response.status===401){
          response=await fetch('/api/development-probability/session',{headers:actorHeader,cache:'no-store'});
        }
        const result=await response.json();if(!response.ok)throw new Error(result.error);return result;
      })
      .then(actor=>{
        if(actor.role==='operator'){
          showCampaignState(true);
          element('freeze').hidden=false;
          element('probability-readiness').hidden=false;
          showProbabilityReadiness();
          loadFreezeProposal().catch(error=>{element('freeze-progress').textContent=error.message;});
        }else if(actor.role==='reviewer'){
          calibrationLanguage=actor.language;
          element('calibration-language').textContent=actor.language==='en'?'English':'German';
          calibration.hidden=false;
          status.textContent=`Reviewer ${actor.actorID} · ${actor.language.toUpperCase()} · Calibration only`;
          loadCalibration().catch(calibrationFailure);
        }else if(actor.role==='verifier'){
          status.textContent=`Independent verifier ${actor.actorID} · Guided qualification review`;
          element('verification').hidden=false;
          loadVerification().catch(error=>{element('verification-progress').textContent=error.message;});
        }else if(['first','second','adjudicator'].includes(actor.role)){
          probabilityRole=actor.role;
          element('probability-review').hidden=false;
          status.textContent=actor.role+' '+actor.actorID+' · '+actor.language.toUpperCase()+' · Guided probability review';
          loadProbabilityStatus().catch(probabilityFailure);
        }else{
          status.textContent='This signed development role has no browser workflow.';
        }
      }).catch(()=>{status.textContent='Actor session expired or invalid. Ask the operator for a new invitation.';});
  }else{showCampaignState();}
}
button.addEventListener('click',async()=>{
  button.disabled=true;status.textContent='Checking selected private development inputs…';gaps.replaceChildren();
  try{
    const response=await fetch(campaignEnabled?'/api/development-start':'/api/development-preflight',{
      method:campaignEnabled?'POST':'GET',
      headers:campaignEnabled?{'X-Development-Action':actionToken,...actorHeader}:{},cache:'no-store'});
    const result=await response.json();
    if(!response.ok)throw new Error(result.error||'Preflight failed');
    status.textContent=result.message;
    for(const gap of result.gaps){const item=document.createElement('li');item.textContent=gap.action;gaps.append(item);}
    button.textContent=campaignEnabled?'Resume Development Audit':'Check Readiness Again';
    if(campaignEnabled)prepare.hidden=false;
  }catch(error){status.textContent=error.message;}
  finally{button.disabled=false;}
});
prepare.addEventListener('click',async()=>{
  prepare.disabled=true;status.textContent='Checking independent calibration references…';
  try{
    const response=await fetch('/api/development-prepare-calibration',{
      method:'POST',headers:{'X-Development-Action':actionToken,...actorHeader},cache:'no-store'});
    const result=await response.json();
    if(!response.ok)throw new Error(result.error||'Calibration preparation failed');
    status.textContent=`Prepared ${result.diagnosticCount} frozen tutorial/calibration items. The independent operator must verify signed authorization with the CLI before calibration.`;
  }catch(error){status.textContent=error.message;}
  finally{prepare.disabled=false;}
});
</script></body></html>"""


DEVELOPMENT_GAP_ACTIONS = {
    "currentAnalysisHarnessDiffersFromFrozenProducer": "Reconcile the current analysis harness with the frozen producer before proceeding.",
    "currentCheckpointHarnessesDifferFromFrozenProducer": "Verify checkpoint exporter fidelity against the frozen producer.",
    "currentAnalysisRulesDifferFromFrozenProducer": "Reconcile the analysis rules with the frozen producer.",
    "currentReservationInventoryDiffersFromFrozenProducer": "Reconcile the reservation inventory with the frozen producer.",
    "humanProbabilityReviewNotAuthorized": "Obtain explicit development human-review authorization bound to this campaign.",
    "humanReviewBudgetNotFrozen": "Complete the calibration and freeze the shared human-review budget.",
    "diagnosticCalibrationNotPrepared": "Prepare and verify independent diagnostic calibration references.",
    "independentProducerFidelityIntegritySignoffMissing": "Obtain independent fidelity and integrity signoff for the selected producer and outputs.",
}


def development_preflight(private_root: Path) -> dict:
    """Recheck inputs on every request and expose only redacted setup state."""
    inventory = build_inventory(private_root, Path(__file__).resolve().parents[1])
    return development_preflight_result(inventory)


def development_campaign_dir(private_root: Path) -> Path:
    directory = private_root / ".development-audit-campaign"
    if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
        raise ValueError("development campaign directory is unsafe")
    return directory


def development_campaign_status(private_root: Path) -> dict:
    directory = development_campaign_dir(private_root)
    path = directory / "campaign.json"
    if path.is_symlink():
        raise ValueError("development campaign record is unsafe")
    if not path.exists():
        return {"started": False, "stage": "setupPreflight"}
    record = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(record, dict) or record.get("schemaVersion") != 1 \
            or record.get("artifactKind") != "developmentAuditCampaign" \
            or record.get("role") != "development" \
            or record.get("stage") != "setupPreflight" \
            or record.get("campaignSHA256") != digest({
                key: value for key, value in record.items() if key != "campaignSHA256"
            }):
        raise ValueError("development campaign record failed integrity validation")
    return {"started": True, "stage": record["stage"], "record": record}


def development_campaign_identity(inventory: dict) -> dict:
    return {
        "frameSHA256": inventory["frameSHA256"],
        "auditDesignSHA256": inventory["auditDesignSHA256"],
        "originalProducerCertificateSHA256": inventory["originalProducerCertificateSHA256"],
        "selectedPrecisionBindingSHA256": inventory["selectedPrecisionBinding"]["selectedPrecisionBindingSHA256"],
        "rawInputFileSHA256": inventory["rawInputFileSHA256"],
        "currentEnvironment": inventory["currentEnvironment"],
    }


def start_development_campaign(private_root: Path) -> dict:
    inventory = build_inventory(private_root, Path(__file__).resolve().parents[1])
    identity = development_campaign_identity(inventory)
    directory = development_campaign_dir(private_root)
    directory.mkdir(mode=0o700, exist_ok=True)
    if directory.is_symlink() or stat.S_IMODE(directory.stat().st_mode) & 0o077:
        raise ValueError("development campaign directory must be private")
    with state_transaction(directory):
        status = development_campaign_status(private_root)
        if status["started"]:
            record = status["record"]
            if record.get("selectedRoot") != str(private_root.resolve()) \
                    or record.get("identity") != identity:
                raise ValueError("development campaign inputs changed; explicit disposition is required")
        else:
            record = {
                "schemaVersion": 1, "artifactKind": "developmentAuditCampaign",
                "role": "development", "stage": "setupPreflight",
                "selectedRoot": str(private_root.resolve()),
                "identity": identity, "createdAtUTC": utc_now(),
            }
            record["campaignSHA256"] = digest(record)
            atomic_private_json(directory / "campaign.json", record)
    result = development_preflight_result(inventory)
    result["stage"] = "setupPreflight"
    result["started"] = True
    return result


def prepare_development_calibration(private_root: Path) -> dict:
    """Prepare a private immutable diagnostic design without opening review access."""
    if not development_campaign_status(private_root)["started"]:
        raise ValueError("start the development campaign before calibration preparation")
    # Revalidate the full selected inventory and the saved campaign binding.
    start_development_campaign(private_root)
    directory = development_campaign_dir(private_root)
    root = private_root.resolve()
    reference_path = private_file(root, root / "independent-diagnostic-reference.json",
                                  "independent diagnostic reference")
    frame_path = private_file(root, root / "source-frame.json", "source frame")
    design_path = private_file(root, root / "audit-design.json", "original audit design")
    reference_bytes = reference_path.read_bytes()
    frame_bytes = frame_path.read_bytes()
    design_bytes = design_path.read_bytes()
    reference = json.loads(reference_bytes)
    frame = json.loads(frame_bytes)
    original = json.loads(design_bytes)
    prepared, receipt = prepare_package(
        frame, original, reference, root, hashlib.sha256(reference_bytes).hexdigest()
    )
    with state_transaction(directory):
        if not development_campaign_status(private_root)["started"]:
            raise ValueError("development campaign changed during preparation")
        if any(path.read_bytes() != snapshot for path, snapshot in (
            (reference_path, reference_bytes), (frame_path, frame_bytes), (design_path, design_bytes)
        )):
            raise ValueError("development calibration inputs changed during preparation")
        # Validate the complete frozen pair before writing either file.
        # Interrupted writes remain safely resumable under the same state lock.
        for name, value in (("calibration-design.json", prepared),
                            ("calibration-preparation.json", receipt)):
            path = directory / name
            if path.is_symlink():
                raise ValueError("calibration preparation contains an unsafe path")
            if path.exists():
                if not path.is_file() or json.loads(path.read_text(encoding="utf-8")) != value:
                    raise ValueError("frozen calibration preparation changed; explicit disposition required")
        for name, value in (("calibration-design.json", prepared),
                            ("calibration-preparation.json", receipt)):
            path = directory / name
            if not path.exists():
                atomic_private_json(path, value)
    return {"prepared": True, "diagnosticCount": len(prepared["diagnosticIDs"]),
            "stage": "setupPreflight", "authorization": "pendingIndependentOperatorApproval"}


def verify_development_calibration_authorization(private_root: Path, authorization: Path,
                                                 signature: Path, verifier_key: Path,
                                                 trusted_key_sha256: str) -> dict:
    """Record a source-bound signed approval under the campaign state lock."""
    if not development_campaign_status(private_root)["started"]:
        raise ValueError("start the development campaign before verifying calibration authorization")
    start_development_campaign(private_root)
    directory = development_campaign_dir(private_root)
    root = private_root.resolve()
    with state_transaction(directory):
        campaign = development_campaign_status(private_root)["record"]
        reference_path = private_file(root, root / "independent-diagnostic-reference.json",
                                      "independent diagnostic reference")
        frame_path = private_file(root, root / "source-frame.json", "source frame")
        design_path = private_file(root, root / "audit-design.json", "original audit design")
        source_inputs = (
            (reference_path, "independent diagnostic reference", reference_path.read_bytes()),
            (frame_path, "source frame", frame_path.read_bytes()),
            (design_path, "original audit design", design_path.read_bytes()),
        )
        reference_bytes, frame_bytes, design_bytes = (entry[2] for entry in source_inputs)
        frame = json.loads(frame_bytes)
        original = json.loads(design_bytes)
        prepared, preparation = prepare_package(
            frame, original, json.loads(reference_bytes), root,
            hashlib.sha256(reference_bytes).hexdigest(),
        )
        for name, expected in (("calibration-design.json", prepared),
                               ("calibration-preparation.json", preparation)):
            path = directory / name
            if path.is_symlink() or not path.is_file() \
                    or json.loads(path.read_text(encoding="utf-8")) != expected:
                raise ValueError("frozen calibration preparation is missing or changed")
        if frame["frameSHA256"] != campaign["identity"]["frameSHA256"] \
                or original["auditDesignSHA256"] != campaign["identity"]["auditDesignSHA256"]:
            raise ValueError("calibration authorization campaign identity changed")
        receipt = verify_authorization(root, campaign, preparation, authorization, signature,
                                       verifier_key, trusted_key_sha256)
        for path, label, snapshot in source_inputs:
            if private_file(root, path, label).read_bytes() != snapshot:
                raise ValueError("development calibration inputs changed during authorization")
        if prepare_package(frame, original, json.loads(reference_bytes), root,
                           hashlib.sha256(reference_bytes).hexdigest()) != (prepared, preparation):
            raise ValueError("development calibration reference evidence changed during authorization")
        path = directory / "calibration-authorization-verification.json"
        if path.is_symlink() or (path.exists() and (
            not path.is_file() or json.loads(path.read_text(encoding="utf-8")) != receipt
        )):
            raise ValueError("frozen calibration authorization changed; explicit disposition required")
        # Keep the verified source location so the later operator can inspect
        # the exact approved timing procedures without resupplying private paths.
        locator = {
            "schemaVersion": 1,
            "artifactKind": "developmentCalibrationAuthorizationLocator",
            "verificationSHA256": receipt["verificationSHA256"],
            "authorizationPath": str(private_file(root, authorization, "calibration authorization")),
            "authorizationFileSHA256": receipt["authorizationFileSHA256"],
            "signaturePath": str(private_file(root, signature, "calibration authorization signature")),
            "signatureSHA256": receipt["signatureSHA256"],
            "verifierKeyPath": str(verifier_key.resolve()),
            "trustedVerifierKeySHA256": receipt["trustedVerifierKeySHA256"],
        }
        locator["locatorSHA256"] = digest(locator)
        locator_path = directory / "calibration-authorization-locator.json"
        if locator_path.is_symlink() or (locator_path.exists() and (
            not locator_path.is_file() or stat.S_IMODE(locator_path.stat().st_mode) != 0o600
            or json.loads(locator_path.read_text(encoding="utf-8")) != locator
        )):
            raise ValueError("verified calibration authorization locator changed")
        if not path.exists():
            atomic_private_json(path, receipt)
        if not locator_path.exists():
            atomic_private_json(locator_path, locator)
    return {"authorization": "independentlyVerifiedCalibrationOnly",
            "verificationSHA256": receipt["verificationSHA256"]}


def _calibration_session_authority(private_root: Path) -> tuple[dict, dict, dict]:
    """Read the sealed authorization receipt and its frozen campaign binding."""
    directory = development_campaign_dir(private_root)
    campaign = development_campaign_status(private_root)
    if not campaign["started"]:
        raise ValueError("start the development campaign before issuing actor sessions")
    receipt_path = directory / "calibration-authorization-verification.json"
    preparation_path = directory / "calibration-preparation.json"
    for path in (receipt_path, preparation_path):
        if path.is_symlink() or not path.is_file() or stat.S_IMODE(path.stat().st_mode) != 0o600:
            raise ValueError("verified calibration authorization and preparation are required")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    preparation = json.loads(preparation_path.read_text(encoding="utf-8"))
    if not isinstance(preparation, dict) or preparation.get("schemaVersion") != 1 \
            or preparation.get("artifactKind") != "developmentCalibrationPreparation" \
            or preparation.get("preparationSHA256") != digest({
                key: value for key, value in preparation.items() if key != "preparationSHA256"
            }):
        raise ValueError("frozen calibration preparation failed integrity validation")
    if not isinstance(receipt, dict) or receipt.get("schemaVersion") != 1 \
            or receipt.get("artifactKind") != "developmentCalibrationAuthorizationVerification" \
            or receipt.get("verificationSHA256") != digest({
        key: value for key, value in receipt.items() if key != "verificationSHA256"
    }) or receipt.get("action") != "humanCalibrationOnly" \
            or receipt.get("role") != "development" \
            or receipt.get("campaignSHA256") != campaign["record"]["campaignSHA256"] \
            or receipt.get("preparationSHA256") != preparation.get("preparationSHA256") \
            or preparation.get("calibrationAuditDesignSHA256") is None \
            or receipt.get("assignedLanguages") != ["de", "en"]:
        raise ValueError("verified calibration authorization does not match this campaign")
    return campaign["record"], preparation, receipt


def _verified_development_calibration_authorization(private_root: Path) -> tuple[dict, dict]:
    """Recheck the original signed approval and return its exact verified contents."""
    directory = development_campaign_dir(private_root)
    campaign, preparation, receipt = _calibration_session_authority(private_root)
    path = directory / "calibration-authorization-locator.json"
    if path.is_symlink() or not path.is_file() or stat.S_IMODE(path.stat().st_mode) != 0o600:
        raise ValueError("verified calibration authorization locator is missing or unsafe")
    locator = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(locator, dict) or locator.get("schemaVersion") != 1 \
            or locator.get("artifactKind") != "developmentCalibrationAuthorizationLocator" \
            or locator.get("locatorSHA256") != digest({
                key: value for key, value in locator.items() if key != "locatorSHA256"
            }) or locator.get("verificationSHA256") != receipt["verificationSHA256"]:
        raise ValueError("verified calibration authorization locator failed integrity validation")
    for field, expected in (
        ("authorizationFileSHA256", receipt["authorizationFileSHA256"]),
        ("signatureSHA256", receipt["signatureSHA256"]),
        ("trustedVerifierKeySHA256", receipt["trustedVerifierKeySHA256"]),
    ):
        if locator.get(field) != expected:
            raise ValueError("verified calibration authorization locator differs from signed approval")
    for field in ("authorizationPath", "signaturePath", "verifierKeyPath"):
        if not isinstance(locator.get(field), str) or not Path(locator[field]).is_absolute():
            raise ValueError("verified calibration authorization locator has an invalid path")
    root = private_root.resolve()
    authorization = private_file(root, Path(locator["authorizationPath"]), "calibration authorization")
    signature = private_file(root, Path(locator["signaturePath"]), "calibration authorization signature")
    verifier_key = Path(locator["verifierKeyPath"])
    independently_verified = verify_authorization(
        root, campaign, preparation, authorization, signature,
        verifier_key, locator["trustedVerifierKeySHA256"],
    )
    if independently_verified != receipt:
        raise ValueError("signed calibration authorization differs from verified approval")
    signed_bytes = authorization.read_bytes()
    if hashlib.sha256(signed_bytes).hexdigest() != receipt["authorizationFileSHA256"]:
        raise ValueError("signed calibration authorization changed during procedure retrieval")
    return json.loads(signed_bytes), receipt


def verified_development_calibration_procedures(private_root: Path) -> dict:
    """Recheck the original signed approval before exposing its procedures to an operator."""
    signed, receipt = _verified_development_calibration_authorization(private_root)
    return {
        "timingEstimatorProcedure": signed["timingEstimatorProcedure"],
        "adjudicationReserveProcedure": signed["adjudicationReserveProcedure"],
        "authorizationVerificationSHA256": receipt["verificationSHA256"],
    }


def issue_development_actor_session(private_root: Path, authorization: Path,
                                    actor_id: str, role: str, language: str | None,
                                    *, signature: Path, verifier_key: Path,
                                    trusted_key_sha256: str,
                                    lifetime_seconds: int = 900) -> str:
    """Issue a local, expiring bearer credential to an independently assigned actor."""
    if not isinstance(lifetime_seconds, int) or not 1 <= lifetime_seconds <= 3600:
        raise ValueError("actor session lifetime must be between 1 and 3600 seconds")
    if not development_campaign_status(private_root)["started"]:
        raise ValueError("start the development campaign before issuing actor sessions")
    # Full preflight checks the selected source and frozen campaign before issuance.
    start_development_campaign(private_root)
    directory = development_campaign_dir(private_root)
    root = private_root.resolve()
    with state_transaction(directory):
        campaign, preparation, receipt = _calibration_session_authority(private_root)
        selected = private_file(root, authorization, "signed calibration authorization")
        signed_bytes = selected.read_bytes()
        signed = json.loads(signed_bytes)
        if hashlib.sha256(signed_bytes).hexdigest() != receipt["authorizationFileSHA256"] \
                or selected.read_bytes() != signed_bytes:
            raise ValueError("signed calibration authorization differs from verified approval")
        independently_verified = verify_authorization(
            root, campaign, preparation, authorization, signature,
            verifier_key, trusted_key_sha256,
        )
        if independently_verified != receipt:
            raise ValueError("signed calibration authorization differs from verified approval")
        if role == "operator":
            valid = actor_id == signed.get("operatorID") and language is None
        elif role == "verifier":
            valid = actor_id == signed.get("independentVerifierID") and language is None
        elif role == "reviewer":
            valid = language in {"en", "de"} and any(
                assignment.get("actorID") == actor_id and language in assignment.get("languages", [])
                for assignment in signed.get("calibrationReviewers", [])
            )
        else:
            valid = False
        if not valid or not isinstance(actor_id, str) or not actor_id.strip():
            raise ValueError("actor role or language was not assigned by signed authorization")
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        record = {
            "schemaVersion": 1,
            "artifactKind": "developmentCalibrationActorSession",
            "campaignSHA256": campaign["campaignSHA256"],
            "verificationSHA256": receipt["verificationSHA256"],
            "sessionSHA256": hashlib.sha256(token.encode("ascii")).hexdigest(),
            "actorID": actor_id,
            "role": role,
            "language": language,
            "issuedAtEpoch": now,
            "expiresAtEpoch": now + lifetime_seconds,
        }
        record["sessionRecordSHA256"] = digest(record)
        sessions_path = directory / "actor-sessions.json"
        if sessions_path.is_symlink() or (sessions_path.exists() and (
            not sessions_path.is_file() or stat.S_IMODE(sessions_path.stat().st_mode) != 0o600
        )):
            raise ValueError("development actor session store is unsafe")
        sessions = json.loads(sessions_path.read_text(encoding="utf-8")) if sessions_path.exists() else []
        if not isinstance(sessions, list):
            raise ValueError("development actor session store is invalid")
        if any(not isinstance(row, dict) or row.get("sessionRecordSHA256") != digest({
            key: value for key, value in row.items() if key != "sessionRecordSHA256"
        }) or not isinstance(row.get("expiresAtEpoch"), int) for row in sessions):
            raise ValueError("development actor session store failed integrity validation")
        # Retain only live sessions. No bearer credential is ever persisted.
        sessions = [row for row in sessions if row["expiresAtEpoch"] > now]
        sessions.append(record)
        atomic_private_json(sessions_path, sessions)
    return token


def development_actor_session(private_root: Path, token: str) -> dict | None:
    if not isinstance(token, str) or not 32 <= len(token) <= 128 or not token.isascii():
        return None
    with state_transaction(development_campaign_dir(private_root)):
        return _development_actor_session_locked(private_root, token)


def _development_actor_session_locked(private_root: Path, token: str) -> dict | None:
    if not isinstance(token, str) or not 32 <= len(token) <= 128 or not token.isascii():
        return None
    directory = development_campaign_dir(private_root)
    campaign, _, receipt = _calibration_session_authority(private_root)
    path = directory / "actor-sessions.json"
    if path.is_symlink() or not path.is_file() \
            or path.stat().st_nlink != 1 or stat.S_IMODE(path.stat().st_mode) != 0o600:
        return None
    sessions = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(sessions, list):
        raise ValueError("development actor session store is invalid")
    expected = hashlib.sha256(token.encode("ascii")).hexdigest()
    now = int(time.time())
    actor = None
    for row in sessions:
        if not isinstance(row, dict) or row.get("sessionRecordSHA256") != digest({
            key: value for key, value in row.items() if key != "sessionRecordSHA256"
        }):
            raise ValueError("development actor session store failed integrity validation")
        if isinstance(row.get("sessionSHA256"), str) \
                and secrets.compare_digest(row["sessionSHA256"], expected) \
                and row.get("campaignSHA256") == campaign["campaignSHA256"] \
                and row.get("verificationSHA256") == receipt["verificationSHA256"] \
                and isinstance(row.get("expiresAtEpoch"), int) \
                and type(row.get("issuedAtEpoch")) is int \
                and row["issuedAtEpoch"] <= now < row["expiresAtEpoch"] \
                and row.get("artifactKind") == "developmentCalibrationActorSession":
            actor = {"actorID": row["actorID"], "role": row["role"],
                    "language": row["language"], "expiresAtEpoch": row["expiresAtEpoch"]}
    return actor


def development_calibration_snapshot(private_root: Path) -> tuple[dict, dict, dict]:
    """Revalidate the independently authorized source and frozen diagnostic design."""
    campaign, preparation, _ = _calibration_session_authority(private_root)
    root = private_root.resolve()
    directory = development_campaign_dir(private_root)
    frame_path = private_file(root, root / "source-frame.json", "source frame")
    original_path = private_file(root, root / "audit-design.json", "original audit design")
    reference_path = private_file(root, root / "independent-diagnostic-reference.json",
                                  "independent diagnostic reference")
    prepared_path = directory / "calibration-design.json"
    if prepared_path.is_symlink() or not prepared_path.is_file() \
            or stat.S_IMODE(prepared_path.stat().st_mode) != 0o600:
        raise ValueError("frozen calibration design is missing or unsafe")
    reference_bytes = reference_path.read_bytes()
    frame = json.loads(frame_path.read_text(encoding="utf-8"))
    original = json.loads(original_path.read_text(encoding="utf-8"))
    prepared, receipt = prepare_package(
        frame, original, json.loads(reference_bytes), root,
        hashlib.sha256(reference_bytes).hexdigest(),
    )
    if receipt != preparation or prepared != json.loads(prepared_path.read_text(encoding="utf-8")) \
            or frame["frameSHA256"] != campaign["identity"]["frameSHA256"] \
            or original["auditDesignSHA256"] != campaign["identity"]["auditDesignSHA256"]:
        raise ValueError("development calibration source or authorization binding changed")
    return frame, prepared, preparation


def guided_reviewer_registration(state_dir: Path, reviewer_id: str, language: str) -> dict | None:
    """Check the entire guided registration store before a reviewer transition."""
    registered = set()
    selected = None
    for row in read_jsonl(state_dir / "reviewers.jsonl"):
        if not isinstance(row, dict) or not isinstance(row.get("reviewerID"), str) \
                or not row["reviewerID"].strip():
            raise ValueError("guided reviewer registration store is malformed")
        if row["reviewerID"] in registered:
            raise ValueError("duplicate guided reviewer registration")
        registered.add(row["reviewerID"])
        declared = row.get("proficiencyLanguage")
        if declared not in {"en", "de"} or row.get("languages") != [declared] \
                or row.get("ontologyAcknowledged") is not True \
                or row.get("privacyAcknowledged") is not True \
                or row.get("languageProficiencyDeclared") is not True \
                or not isinstance(row.get("registeredAtUTC"), str) \
                or not row["registeredAtUTC"].strip():
            raise ValueError("guided reviewer registration store has invalid declarations")
        if row["reviewerID"] == reviewer_id:
            if declared != language:
                raise ValueError("guided reviewer registration differs from signed language or declarations")
            selected = row
    return selected


def guided_context_ranges(private_root: Path, frame: dict) -> dict[str, tuple[int, int]]:
    """Verify private sample bundles and bind normalized context spans to physical IDs."""
    root = private_root.resolve()
    index_path = private_file(root, root / "bundle-index.json", "source bundle index")
    index = json.loads(index_path.read_text(encoding="utf-8"))
    if not isinstance(index, dict):
        raise ValueError("source bundle index is malformed")
    eligible = {doc["documentID"] for doc in frame["documents"]
                if doc["disposition"] == "eligible"}
    if set(index) != eligible:
        raise ValueError("source bundle index differs from eligible development documents")
    paths = {doc_id: str(private_file(root, Path(path), f"bundle {doc_id}"))
             for doc_id, path in index.items() if isinstance(doc_id, str) and isinstance(path, str)}
    if len(paths) != len(index):
        raise ValueError("source bundle index is malformed")
    ranges: dict[str, tuple[int, int]] = {}
    validate_frame_source_bundles(frame, paths, context_ranges=ranges)
    return ranges


def development_calibration_next(private_root: Path, actor: dict) -> dict:
    """Serve a single actor's blind diagnostic progress without private answer keys."""
    directory = development_campaign_dir(private_root)
    with state_transaction(directory):
        frame, design, preparation = development_calibration_snapshot(private_root)
        if (directory / "calibration-evidence-source.json").exists() \
                or (directory / "calibration-evidence-source.json").is_symlink():
            return {"stage": "calibrationFrozen", "item": None}
        if actor["role"] != "reviewer":
            return {"stage": "independentVerificationPending" if actor["role"] == "verifier"
                    else "calibrationInProgress", "item": None}
        reviewer_id, language = actor["actorID"], actor["language"]
        chosen = preparation["diagnostics"][language]
        ids = [chosen["tutorial"], *chosen["calibration"]]
        if guided_reviewer_registration(directory, reviewer_id, language) is None:
            return {"stage": "registration", "item": None, "completed": 0, "total": len(ids)}
        completed = {
            row["itemID"] for row in read_jsonl(directory / "submissions.jsonl")
            if row.get("reviewerID") == reviewer_id and row.get("queue") == "diagnostic"
            and row.get("pass") == "first"
        }
        if not completed <= set(ids):
            raise ValueError("reviewer completed an unassigned diagnostic item")
        progress = {"completed": len(completed), "total": len(ids)}
        if len(completed) == len(ids):
            qualifications = [row for row in read_jsonl(directory / "qualifications.jsonl")
                              if row.get("reviewerID") == reviewer_id and row.get("language") == language]
            if len(qualifications) > 1:
                raise ValueError("duplicate guided reviewer qualification")
            if qualifications:
                _validate_guided_qualification(private_root, frame, design, preparation,
                                               qualifications[0])
                return {"stage": "qualified" if qualifications[0]["status"] == "qualified"
                        else "notQualified", "item": None, **progress}
            return {"stage": "awaitingQualification", "item": None, **progress}
        item, message = next_item(frame, design, directory, reviewer_id,
                                  queue="diagnostic", review_pass="first")
        if item is None:
            return {"stage": "blocked", "item": None, "statusMessage": message, **progress}
        timer = review_timer_summary(read_jsonl(directory / "timer-events.jsonl"), design)
        if reviewer_id not in timer["activeReviewers"]:
            return {"stage": "paused", "item": None, **progress}
        location, length = guided_context_ranges(private_root, frame)[item["itemID"]]
        item = {**item, "contextUtf16Location": location, "contextUtf16Length": length}
        return {"stage": "exercise", "item": item, "step": "tutorial" if item["itemID"] == ids[0]
                else "scoredCalibration", "allowedPOS": sorted(VALID_POS), **progress}


def development_calibration_mutation(private_root: Path, actor: dict,
                                     operation: str, body: dict) -> dict:
    """Apply reviewer-only calibration operations under the shared state lock."""
    if actor["role"] != "reviewer" or actor["language"] not in {"en", "de"}:
        raise PermissionError("calibration exercise requires an assigned reviewer session")
    if not isinstance(body, dict):
        raise ValueError("calibration action requires an object")
    allowed = {
        "register": {"ontologyAcknowledged", "privacyAcknowledged",
                     "languageProficiencyDeclared", "proficiencyLanguage"},
        "timer": {"action"},
        "submit": {"itemID", "action", "lemma", "pos", "reason"},
    }[operation]
    if set(body) - allowed:
        raise ValueError("calibration action includes unassigned fields")
    directory = development_campaign_dir(private_root)
    with state_transaction(directory):
        if (directory / "calibration-evidence-source.json").exists() \
                or (directory / "calibration-evidence-source.json").is_symlink():
            raise ValueError("calibration is sealed; reviewer mutation is closed")
        frame, design, preparation = development_calibration_snapshot(private_root)
        reviewer_id, language = actor["actorID"], actor["language"]
        if operation == "register":
            if body.get("privacyAcknowledged") is not True \
                    or body.get("languageProficiencyDeclared") is not True \
                    or body.get("proficiencyLanguage") != language:
                raise ValueError("reviewer must declare privacy and signed-language proficiency")
            guided_reviewer_registration(directory, reviewer_id, language)
            result = register_reviewer.__wrapped__(directory, reviewer_id, [language],
                                                   body.get("ontologyAcknowledged"),
                                                   privacy_acknowledged=True,
                                                   proficiency_language=language)
            return {"registered": True, "reviewerID": result["reviewerID"]}
        chosen = preparation["diagnostics"][language]
        ids = [chosen["tutorial"], *chosen["calibration"]]
        if guided_reviewer_registration(directory, reviewer_id, language) is None:
            raise ValueError("register before starting calibration")
        if operation == "timer":
            action = body.get("action")
            if action == "start":
                item, message = next_item(frame, design, directory, reviewer_id,
                                          queue="diagnostic", review_pass="first")
                if item is None or item["itemID"] not in ids:
                    raise ValueError(f"calibration is unavailable: {message}")
                guided_context_ranges(private_root, frame)[item["itemID"]]
            result = record_timer_event.__wrapped__(directory, design, reviewer_id, action)
            return {"active": reviewer_id in result["activeReviewers"],
                    "personSeconds": result["personSeconds"], "capReached": result["capReached"]}
        if body.get("itemID") not in ids:
            raise ValueError("diagnostic item is outside the assigned calibration")
        guided_context_ranges(private_root, frame)[body["itemID"]]
        submitted = {"reviewerID": reviewer_id, "queue": "diagnostic", "pass": "first",
                     **body}
        result = save_submission.__wrapped__(frame, design, directory, submitted)
        completed = {
            row["itemID"] for row in read_jsonl(directory / "submissions.jsonl")
            if row.get("reviewerID") == reviewer_id and row.get("queue") == "diagnostic"
            and row.get("pass") == "first"
        }
        if set(ids) <= completed:
            record_timer_event.__wrapped__(directory, design, reviewer_id, "pause")
        return result


def _guided_verification_task(private_root: Path, frame: dict, design: dict,
                              preparation: dict, reviewer_id: str, language: str) -> dict | None:
    """Reconstruct every diagnostic response and independently verified private key."""
    directory = development_campaign_dir(private_root)
    if guided_reviewer_registration(directory, reviewer_id, language) is None:
        raise ValueError("qualification requires a signed, registered reviewer")
    chosen = preparation["diagnostics"][language]
    item_ids = [chosen["tutorial"], *chosen["calibration"]]
    submissions = [row for row in read_jsonl(directory / "submissions.jsonl")
                   if row.get("reviewerID") == reviewer_id and row.get("queue") == "diagnostic"
                   and row.get("pass") == "first"]
    if any(row.get("itemID") not in item_ids
           or row.get("frameSHA256") != frame["frameSHA256"]
           or row.get("auditDesignSHA256") != design["auditDesignSHA256"]
           or row.get("humanProvenance") is not True for row in submissions):
        raise ValueError("guided diagnostic responses do not match the frozen assignment")
    by_id = {row["itemID"]: row for row in submissions}
    if len(by_id) != len(submissions):
        raise ValueError("duplicate guided diagnostic responses")
    if len(by_id) != len(item_ids):
        return None
    root = private_root.resolve()
    reference_path = private_file(root, root / "independent-diagnostic-reference.json",
                                  "independent diagnostic reference")
    reference = json.loads(reference_path.read_text(encoding="utf-8"))
    reference_by_id = {row["itemID"]: row for row in reference["items"]}
    if hashlib.sha256(reference_path.read_bytes()).hexdigest() != preparation["independentReferenceFileSHA256"] \
            or digest(reference["rubric"]) != preparation["rubricSHA256"]:
        raise ValueError("guided reference or scoring procedure changed")
    physical_ranges = guided_context_ranges(private_root, frame)
    items = []
    for item_id in item_ids:
        response = by_id[item_id]
        answer = reference_by_id[item_id]
        location, length = physical_ranges[item_id]
        source = blind_item(frame, item_id)
        items.append({
            "step": "tutorial" if item_id == chosen["tutorial"] else "scoredCalibration",
            "itemID": item_id,
            "source": {"surface": source["surface"], "context": source["context"],
                       "contextUtf16Location": location, "contextUtf16Length": length},
            "submitted": {key: response.get(key) for key in ("action", "lemma", "pos", "reason")},
            "reference": {"lemma": answer["lemma"], "pos": answer["pos"]},
            "submissionSHA256": digest(response), "referenceItemSHA256": digest(answer),
        })
    return {"reviewerID": reviewer_id, "language": language,
            "rubric": reference["rubric"][language],
            "rubricSHA256": preparation["rubricSHA256"],
            "referenceFileSHA256": preparation["independentReferenceFileSHA256"],
            "items": items}


def _validated_guided_decisions(task: dict, decisions: object) -> list[dict]:
    scored = [item for item in task["items"] if item["step"] == "scoredCalibration"]
    if not isinstance(decisions, list) or len(decisions) != len(scored):
        raise ValueError("independent qualification requires both scored decisions")
    checked = []
    for item, decision in zip(scored, decisions):
        if not isinstance(decision, dict) or set(decision) != {
            "itemID", "submissionSHA256", "referenceItemSHA256", "assessment", "reason"
        } or any(decision[name] != item[name] for name in (
            "itemID", "submissionSHA256", "referenceItemSHA256"
        )):
            raise ValueError("scored decision differs from the frozen diagnostic evidence")
        assessment, reason = decision["assessment"], decision["reason"]
        if assessment not in {"acceptable", "notAcceptable", "unableToAssess"} \
                or not isinstance(reason, str) or len(reason) > 3000:
            raise ValueError("invalid independent scored decision")
        same_answer = (item["submitted"]["action"] == "approve"
                       and item["submitted"]["lemma"] == item["reference"]["lemma"]
                       and item["submitted"]["pos"] == item["reference"]["pos"])
        if assessment == "acceptable" and item["submitted"]["action"] != "approve":
            raise ValueError("a non-answer cannot pass known-reference calibration")
        if (assessment != "acceptable" or not same_answer) and not reason.strip():
            raise ValueError("independent scoring discrepancy requires a reason")
        checked.append({**decision, "reason": reason.strip()})
    return checked


def _validate_guided_qualification(private_root: Path, frame: dict, design: dict,
                                   preparation: dict, row: dict) -> None:
    """Recheck a stored verdict against the original frozen answers and attestation."""
    if not isinstance(row, dict) or row.get("qualificationSHA256") != digest({
        key: value for key, value in row.items() if key != "qualificationSHA256"
    }):
        raise ValueError("guided reviewer qualification changed")
    reviewer_id, language = row.get("reviewerID"), row.get("language")
    if not isinstance(reviewer_id, str) or language not in {"en", "de"}:
        raise ValueError("guided reviewer qualification has an invalid reviewer or language")
    task = _guided_verification_task(private_root, frame, design, preparation, reviewer_id, language)
    attestation = row.get("independentVerification")
    _, _, authorization = _calibration_session_authority(private_root)
    if task is None or not isinstance(attestation, dict) \
            or set(attestation) != {
                "verifierID", "authorizationVerificationSHA256", "rubricSHA256",
                "referenceFileSHA256", "tutorialSubmissionSHA256",
                "tutorialReferenceItemSHA256", "scoredDecisions",
            } or not isinstance(attestation["verifierID"], str) \
            or not attestation["verifierID"].strip() \
            or attestation["verifierID"] == reviewer_id \
            or attestation["authorizationVerificationSHA256"] != authorization["verificationSHA256"] \
            or attestation["rubricSHA256"] != task["rubricSHA256"] \
            or attestation["referenceFileSHA256"] != task["referenceFileSHA256"] \
            or attestation["tutorialSubmissionSHA256"] != task["items"][0]["submissionSHA256"] \
            or attestation["tutorialReferenceItemSHA256"] != task["items"][0]["referenceItemSHA256"]:
        raise ValueError("guided reviewer qualification lacks its signed independent evidence")
    checked = _validated_guided_decisions(task, attestation["scoredDecisions"])
    passed = all(decision["assessment"] == "acceptable" for decision in checked)
    item_ids = [item["itemID"] for item in task["items"]]
    if row.get("schemaVersion") != 1 or row.get("artifactKind") != "humanReviewerQualification" \
            or row.get("humanProvenance") is not True \
            or row.get("frameSHA256") != frame["frameSHA256"] \
            or row.get("auditDesignSHA256") != design["auditDesignSHA256"] \
            or row.get("calibrationItemIDs") != item_ids \
            or row.get("calibrationSubmissionSHA256ByItemID") != {
                item["itemID"]: item["submissionSHA256"] for item in task["items"]
            } or row.get("calibrationReferenceSHA256") != task["referenceFileSHA256"] \
            or row.get("calibrationResult") != ("passedKnownReferenceCalibration" if passed
                                                    else "didNotPassKnownReferenceCalibration") \
            or row.get("status") != ("qualified" if passed else "exploratory") \
            or not isinstance(row.get("recordedAtUTC"), str) \
            or not row["recordedAtUTC"].strip() \
            or row.get("limitations") != ([] if passed else [
                "Calibration did not pass the independently verified scored items"
            ]):
        raise ValueError("guided reviewer qualification verdict conflicts with independent evidence")


def development_calibration_verification_next(private_root: Path, actor: dict) -> dict:
    if actor["role"] != "verifier":
        raise PermissionError("independent qualification requires a signed verifier session")
    directory = development_campaign_dir(private_root)
    with state_transaction(directory):
        frame, design, preparation = development_calibration_snapshot(private_root)
        if (directory / "calibration-evidence-source.json").exists() \
                or (directory / "calibration-evidence-source.json").is_symlink():
            return {"stage": "calibrationFrozen", "remainingReviewers": 0}
        qualified = read_jsonl(directory / "qualifications.jsonl")
        seen = set()
        for row in qualified:
            key = (row.get("reviewerID"), row.get("language"))
            if key in seen:
                raise ValueError("guided qualification evidence was duplicated")
            _validate_guided_qualification(private_root, frame, design, preparation, row)
            seen.add(key)
        registrations = read_jsonl(directory / "reviewers.jsonl")
        for row in sorted(registrations, key=lambda entry: entry["reviewerID"]):
            reviewer_id, language = row["reviewerID"], row["proficiencyLanguage"]
            if reviewer_id == actor["actorID"]:
                raise ValueError("independent verifier cannot qualify their own review")
            if (reviewer_id, language) in seen:
                continue
            task = _guided_verification_task(private_root, frame, design, preparation,
                                              reviewer_id, language)
            if task is not None:
                return {"stage": "verify", **task}
        return {"stage": "waitingForDiagnosticResponses", "remainingReviewers":
                len(registrations) - len(seen)}


def development_calibration_qualify(private_root: Path, actor: dict, body: dict) -> dict:
    """Persist a signed-verifier attestation with immutable scored-answer bindings."""
    if actor["role"] != "verifier":
        raise PermissionError("independent qualification requires a signed verifier session")
    if not isinstance(body, dict) or set(body) != {
        "reviewerID", "language", "rubricSHA256", "referenceFileSHA256",
        "decisions", "attested",
    } or body["attested"] is not True:
        raise ValueError("independent verifier must attest the exact frozen calibration")
    reviewer_id, language = body["reviewerID"], body["language"]
    if reviewer_id == actor["actorID"] or language not in {"en", "de"}:
        raise ValueError("independent verifier cannot assess their own or another-language work")
    directory = development_campaign_dir(private_root)
    with state_transaction(directory):
        if (directory / "calibration-evidence-source.json").exists() \
                or (directory / "calibration-evidence-source.json").is_symlink():
            raise ValueError("calibration is sealed; qualification mutation is closed")
        frame, design, preparation = development_calibration_snapshot(private_root)
        task = _guided_verification_task(private_root, frame, design, preparation,
                                         reviewer_id, language)
        if task is None or body["rubricSHA256"] != task["rubricSHA256"] \
                or body["referenceFileSHA256"] != task["referenceFileSHA256"]:
            raise ValueError("qualification is incomplete or the frozen reference changed")
        checked = _validated_guided_decisions(task, body["decisions"])
        _, _, authorization = _calibration_session_authority(private_root)
        attestation = {
            "verifierID": actor["actorID"],
            "authorizationVerificationSHA256": authorization["verificationSHA256"],
            "rubricSHA256": task["rubricSHA256"],
            "referenceFileSHA256": task["referenceFileSHA256"],
            "tutorialSubmissionSHA256": task["items"][0]["submissionSHA256"],
            "tutorialReferenceItemSHA256": task["items"][0]["referenceItemSHA256"],
            "scoredDecisions": checked,
        }
        passed = all(decision["assessment"] == "acceptable" for decision in checked)
        recorded = record_reviewer_qualification.__wrapped__(
            frame, design, directory, reviewer_id=reviewer_id, language=language,
            calibration_item_ids=[item["itemID"] for item in task["items"]],
            calibration_result=("passedKnownReferenceCalibration" if passed
                                else "didNotPassKnownReferenceCalibration"),
            calibration_reference_sha256=task["referenceFileSHA256"],
            limitations=["Calibration did not pass the independently verified scored items"]
            if not passed else [], independent_verification=attestation,
        )
        return {"recorded": True, "reviewerID": reviewer_id,
                "language": language, "status": recorded["status"]}


def development_preflight_result(inventory: dict) -> dict:
    return {
        "status": inventory["status"],
        "gaps": [{"code": code, "action": DEVELOPMENT_GAP_ACTIONS.get(code, "Resolve the pending development input validation requirement.")}
                 for code in inventory["gaps"]],
        "message": ("Input inventory validated. Guided authorization and review are pending."
                    if not inventory["gaps"] else
                    "Development setup needs the following checks before human review."),
    }


@contextmanager
def development_server_lease(private_root: Path):
    """Keep one active campaign launcher for the selected private root."""
    path = private_root / ".development-audit-server.lock"
    if path.is_symlink():
        raise ValueError("development campaign server lock is unsafe")
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        if os.fstat(fd).st_nlink != 1 or not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("development campaign server lock is unsafe")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("development campaign is already active") from exc
        yield
    finally:
        os.close(fd)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class JSONLJournalIntegrityError(ValueError):
    def __init__(self, path: Path, payload: bytes, *, reason: str, message: str,
                 validated_prefix_bytes: int, validated_record_count: int):
        prefix = payload[:validated_prefix_bytes]
        self.recovery_state = {
            "status": "operatorRecoveryRequired",
            "journalName": path.name,
            "reason": reason,
            "validatedPrefix": {
                "byteCount": validated_prefix_bytes,
                "recordCount": validated_record_count,
                "sha256": hashlib.sha256(prefix).hexdigest(),
            },
            "originalByteCount": len(payload),
            "originalSHA256": hashlib.sha256(payload).hexdigest(),
        }
        super().__init__(message)


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    payload = path.read_bytes()
    if not payload:
        return []
    rows = []
    validated_prefix_bytes = 0
    validated_record_count = 0
    for raw_line in payload.split(b"\n")[:-1]:
        record_end = validated_prefix_bytes + len(raw_line) + 1
        try:
            line = raw_line.decode("utf-8")
        except UnicodeDecodeError as error:
            raise JSONLJournalIntegrityError(
                path, payload, reason="invalidUTF8", message="JSONL journal is not valid UTF-8",
                validated_prefix_bytes=validated_prefix_bytes,
                validated_record_count=validated_record_count,
            ) from error
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as error:
                raise JSONLJournalIntegrityError(
                    path, payload, reason="malformedJSON", message="JSONL journal contains malformed JSON",
                    validated_prefix_bytes=validated_prefix_bytes,
                    validated_record_count=validated_record_count,
                ) from error
            validated_record_count += 1
        validated_prefix_bytes = record_end
    if not payload.endswith(b"\n"):
        raise JSONLJournalIntegrityError(
            path, payload, reason="incompleteFinalRecord",
            message="JSONL journal has incomplete final record",
            validated_prefix_bytes=validated_prefix_bytes,
            validated_record_count=validated_record_count,
        )
    return rows


def append_jsonl(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        read_jsonl(path)
    payload = (json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
    fd = os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
    try:
        offset = 0
        while offset < len(payload):
            try:
                written = os.write(fd, payload[offset:])
            except InterruptedError:
                continue
            if written <= 0:
                raise OSError("JSONL append made no progress")
            offset += written
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_private_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         delete=False) as output:
            temporary = Path(output.name)
            os.chmod(temporary, 0o600)
            json.dump(value, output, ensure_ascii=False, indent=2, sort_keys=True)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def immutable_private_json(path: Path, value: dict) -> None:
    """Commit a private evidence file once, preserving identical retries."""
    payload = (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    immutable_private_bytes(path, payload)


def immutable_private_bytes(path: Path, payload: bytes) -> None:
    """Commit exact private bytes once, preserving identical retries."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError("immutable development evidence path is unsafe")
    if path.exists():
        if not path.is_file() or stat.S_IMODE(path.stat().st_mode) != 0o600 \
                or path.read_bytes() != payload:
            raise ValueError("immutable development evidence conflicts with existing contents")
        return
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
            temporary = Path(output.name)
            os.chmod(temporary, 0o600)
            output.write(payload)
            output.flush()
            os.fsync(output.fileno())
        try:
            os.link(temporary, path, follow_symlinks=False)
        except FileExistsError:
            if path.is_symlink() or not path.is_file() \
                    or stat.S_IMODE(path.stat().st_mode) != 0o600 \
                    or path.read_bytes() != payload:
                raise ValueError("concurrent immutable development evidence conflicts")
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def imported_calibration(state_dir: Path) -> dict | None:
    path = state_dir / "calibration-evidence.json"
    if not path.is_file():
        return None
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or digest({
        key: entry for key, entry in value.items() if key != "calibrationEvidenceSHA256"
    }) != value.get("calibrationEvidenceSHA256"):
        raise ValueError("imported calibration evidence was modified")
    return value


@contextmanager
def state_transaction(state_dir: Path):
    """Serialize review-state transactions across threads and local processes."""
    state_dir.mkdir(parents=True, exist_ok=True)
    fd = os.open(state_dir / ".review-state.lock", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def _terminal_path(state_dir: Path) -> Path:
    return state_dir / "terminal-review-snapshot.json"


def _terminal_exists(state_dir: Path) -> bool:
    path = _terminal_path(state_dir)
    return path.exists() or path.is_symlink()


def _require_review_collection_open(state_dir: Path) -> None:
    if _terminal_exists(state_dir):
        raise ValueError("terminal review snapshot has closed collection")


def serialized_state_change(function=None, *, allow_terminal=False):
    if function is None:
        return partial(serialized_state_change, allow_terminal=allow_terminal)
    parameters = list(inspect.signature(function).parameters)
    state_dir_position = parameters.index("state_dir")

    @wraps(function)
    def wrapped(*args, **kwargs):
        state_dir = kwargs.get("state_dir")
        if state_dir is None:
            state_dir = args[state_dir_position]
        with state_transaction(state_dir):
            if not allow_terminal:
                _require_review_collection_open(state_dir)
            return function(*args, **kwargs)

    return wrapped


@serialized_state_change(allow_terminal=True)
def import_calibration_evidence(frame: dict, design: dict, state_dir: Path, evidence: dict) -> dict:
    if design["role"] == "development" and design["reviewBudget"]["status"] != "frozen":
        raise ValueError("development calibration import requires a frozen review budget")
    source = validate_calibration_evidence(evidence, frame, design)
    existing = imported_calibration(state_dir)
    if existing is not None:
        if existing != evidence:
            raise ValueError("calibration evidence is immutable after import")
        return existing
    _require_review_collection_open(state_dir)
    if any(read_jsonl(state_dir / name) for name in (
        "submissions.jsonl", "qualifications.jsonl", "adjudications.jsonl"
    )) or (state_dir / "first-pass-roster-seal.json").exists():
        raise ValueError("import calibration before beginning frozen review")
    reviewers = read_jsonl(state_dir / "reviewers.jsonl")
    if reviewers != source["reviewers"][:len(reviewers)]:
        raise ValueError("target registrations conflict with calibration")
    expected_events = source["timerEvents"] if design["role"] == "development" else []
    events = read_jsonl(state_dir / "timer-events.jsonl")
    if events != expected_events[:len(events)]:
        raise ValueError("target timer history conflicts with calibration")
    # These are recoverable staging writes. The evidence marker commits the import last.
    for reviewer in source["reviewers"][len(reviewers):]:
        append_jsonl(state_dir / "reviewers.jsonl", reviewer)
    for event in expected_events[len(events):]:
        append_jsonl(state_dir / "timer-events.jsonl", event)
    atomic_private_json(state_dir / "calibration-evidence.json", evidence)
    return evidence


@serialized_state_change
def export_calibration_evidence(frame: dict, design: dict, state_dir: Path, output: Path) -> dict:
    if design["role"] != "development" or design["reviewBudget"]["status"] != "calibrationRequired":
        raise ValueError("calibration export requires a development design awaiting calibration")
    source = export_human_label_log_unlocked(frame, design, state_dir)
    evidence = {
        "schemaVersion": 1,
        "artifactKind": "humanCalibrationEvidence",
        "sourceFrame": frame,
        "sourceDesign": design,
        "sourceHumanLabelLog": source,
    }
    evidence["calibrationEvidenceSHA256"] = digest(evidence)
    validate_calibration_evidence(evidence, frame, design)
    atomic_private_json(output, evidence)
    return evidence


_CALIBRATION_SOURCE_FILES = (
    "reviewers.jsonl", "submissions.jsonl", "qualifications.jsonl",
    "timer-events.jsonl", "adjudications.jsonl",
)


def _calibration_source_fingerprint(directory: Path) -> str:
    """Bind the freeze to exact source bytes, including absent optional journals."""
    hashes = {}
    for name in _CALIBRATION_SOURCE_FILES:
        path = directory / name
        if path.is_symlink() or (path.exists() and (
            not path.is_file() or stat.S_IMODE(path.stat().st_mode) != 0o600
        )):
            raise ValueError("calibration source journal is unsafe")
        hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
    return digest(hashes)


def _development_freeze_proposal_locked(private_root: Path) -> tuple[dict, dict, dict, dict]:
    """Check complete signed EN/DE coverage and all source evidence under the writer lock."""
    directory = development_campaign_dir(private_root)
    frame, design, preparation = development_calibration_snapshot(private_root)
    procedures = verified_development_calibration_procedures(private_root)
    log = export_human_label_log_unlocked(frame, design, directory)
    if log["timerSummary"]["activeReviewers"]:
        raise ValueError("pause all calibration sessions before freezing the budget")
    # An expired session must be explicitly settled before its source is sealed.
    sessions = {}
    for event in log["timerEvents"]:
        sessions[event["reviewerID"]] = event["action"] == "start"
    if any(sessions.values()):
        raise ValueError("close all calibration timer intervals before freezing the budget")
    registrations = log["reviewers"]
    qualifications = log["qualifications"]
    if not registrations or len(qualifications) != len(registrations):
        raise ValueError("all registered calibration reviewers require independent qualification")
    registered = {}
    for row in registrations:
        reviewer_id = row.get("reviewerID")
        language = row.get("proficiencyLanguage")
        guided_reviewer_registration(directory, reviewer_id, language)
        registered[reviewer_id] = language
    if len(registered) != len(registrations):
        raise ValueError("calibration registration is duplicated")
    seen = set()
    qualified_languages = set()
    for row in qualifications:
        reviewer_id, language = row.get("reviewerID"), row.get("language")
        if reviewer_id in seen or registered.get(reviewer_id) != language:
            raise ValueError("calibration qualification does not match signed reviewer registration")
        _validate_guided_qualification(private_root, frame, design, preparation, row)
        seen.add(reviewer_id)
        if row["status"] == "qualified":
            qualified_languages.add(language)
    if qualified_languages != {"en", "de"}:
        raise ValueError("independently verified qualified reviewers are required in EN and DE")
    source_sha = _calibration_source_fingerprint(directory)
    proposal = {
        "sourceJournalSHA256": source_sha,
        "sourceFrameSHA256": frame["frameSHA256"],
        "calibrationDesignSHA256": design["auditDesignSHA256"],
        "authorizationVerificationSHA256": procedures["authorizationVerificationSHA256"],
        "observedPersonSeconds": log["timerSummary"]["personSeconds"],
        "diagnosticJudgments": len(log["entries"]),
        "reviewerCount": len(registrations),
        "qualifiedLanguages": sorted(qualified_languages),
    }
    proposal["proposalSHA256"] = digest(proposal)
    return frame, design, log, {**proposal, **procedures}


def _frozen_calibration_status_locked(private_root: Path, proposal: dict,
                                      frame: dict, calibration_design: dict,
                                      source_log: dict) -> dict:
    directory = development_campaign_dir(private_root)
    evidence_path = directory / "calibration-evidence-source.json"
    if not evidence_path.exists() and not evidence_path.is_symlink():
        return {"stage": "calibrationReadyToFreeze", "frozen": False}
    if evidence_path.is_symlink() or not evidence_path.is_file() \
            or stat.S_IMODE(evidence_path.stat().st_mode) != 0o600:
        raise ValueError("sealed calibration source evidence is unsafe")
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    validate_calibration_evidence(evidence, frame, calibration_design)
    sealed_log = evidence["sourceHumanLabelLog"]
    if evidence["sourceFrame"] != frame or evidence["sourceDesign"] != calibration_design \
            or any(sealed_log.get(key) != source_log.get(key) for key in (
                "entries", "adjudications", "reviewers", "qualifications", "timerEvents",
                "firstPassRosterSeal",
            )):
        raise ValueError("sealed calibration source differs from the current signed evidence")
    receipt_path = directory / "calibration-freeze.json"
    if not receipt_path.exists() and not receipt_path.is_symlink():
        return {"stage": "freezeRecoveryRequired", "frozen": False}
    if receipt_path.is_symlink() or not receipt_path.is_file() \
            or stat.S_IMODE(receipt_path.stat().st_mode) != 0o600:
        raise ValueError("calibration freeze receipt is unsafe")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    if receipt.get("freezeSHA256") != digest({
        key: value for key, value in receipt.items() if key != "freezeSHA256"
    }) or receipt.get("sourceJournalSHA256") != proposal["sourceJournalSHA256"] \
            or receipt.get("proposalSHA256") != proposal["proposalSHA256"] \
            or receipt.get("calibrationEvidenceSHA256") != evidence.get("calibrationEvidenceSHA256"):
        raise ValueError("frozen calibration receipt conflicts with source evidence")
    target = directory / "frozen-review-state"
    if target.is_symlink() or (target.exists() and not target.is_dir()):
        raise ValueError("frozen review directory is unsafe")
    design_path = target / "audit-design.json"
    if design_path.is_symlink() or not design_path.is_file() \
            or stat.S_IMODE(design_path.stat().st_mode) != 0o600:
        raise ValueError("frozen review design is missing or unsafe")
    design = json.loads(design_path.read_text(encoding="utf-8"))
    frame = evidence["sourceFrame"]
    validate_design(frame, design)
    if design["auditDesignSHA256"] != receipt["frozenAuditDesignSHA256"]:
        raise ValueError("frozen review design differs from approved freeze")
    validate_calibration_evidence(evidence, frame, design)
    imported = imported_calibration(target)
    if imported != evidence:
        return {"stage": "freezeRecoveryRequired", "frozen": False}
    with state_transaction(target):
        source_reviewers = evidence["sourceHumanLabelLog"]["reviewers"]
        source_events = evidence["sourceHumanLabelLog"]["timerEvents"]
        if read_jsonl(target / "reviewers.jsonl")[:len(source_reviewers)] != source_reviewers \
                or read_jsonl(target / "timer-events.jsonl")[:len(source_events)] != source_events:
            raise ValueError("frozen review state does not preserve calibration person-time and registrations")
    return {"stage": "frozenReviewPrepared", "frozen": True,
            "frozenAuditDesignSHA256": design["auditDesignSHA256"],
            "calibrationEvidenceSHA256": evidence["calibrationEvidenceSHA256"]}


def development_calibration_freeze_proposal(private_root: Path) -> dict:
    directory = development_campaign_dir(private_root)
    with state_transaction(directory):
        frame, design, source_log, proposal = _development_freeze_proposal_locked(private_root)
        return {**proposal, **_frozen_calibration_status_locked(
            private_root, proposal, frame, design, source_log,
        )}


def _development_regeneration_inputs_locked(private_root: Path) -> tuple[Path, dict, dict, dict]:
    """Revalidate original campaign custody, the completed freeze, and the selected producer inputs."""
    repo = Path(__file__).resolve().parents[1]
    directory = development_campaign_dir(private_root)
    campaign, _, authorization = _calibration_session_authority(private_root)
    inventory = build_inventory(private_root, repo)
    if campaign["selectedRoot"] != str(private_root.resolve()) \
            or campaign["identity"] != development_campaign_identity(inventory):
        raise ValueError("original development campaign inputs changed")
    frame, calibration_design, source_log, proposal = _development_freeze_proposal_locked(private_root)
    status = _frozen_calibration_status_locked(private_root, proposal, frame, calibration_design, source_log)
    if not status["frozen"]:
        raise ValueError("complete the signed calibration freeze before selecting a regeneration")
    lexical_root = directory / "regeneration"
    development_package_path(lexical_root, lexical_root / DEVELOPMENT_REGENERATION_INPUTS[0])
    root = lexical_root.resolve()
    names = DEVELOPMENT_REGENERATION_INPUTS
    paths = {name: development_package_path(root, root / name) for name in names}
    root_status = root.stat()
    if any(not path.is_file() or path.stat().st_nlink != 1 for path in paths.values()):
        raise ValueError("regeneration requires independent regular input files")
    loaded = {name: read_private(root, path, name) for name, path in paths.items()}
    frozen = json.loads((directory / "frozen-review-state" / "audit-design.json").read_bytes())
    selected_frame, selected_design = loaded[names[0]][0], loaded[names[1]][0]
    if selected_frame != frame or selected_design != frozen \
            or selected_design["auditDesignSHA256"] != status["frozenAuditDesignSHA256"]:
        raise ValueError("regeneration differs from the original frame or frozen review design")
    certificate, certificate_file_sha = loaded[names[4]]
    validate_certificate(certificate, phase="preOutput")
    if "developmentProducerRunID" not in certificate:
        raise ValueError("regeneration requires a producer-bound development certificate")
    if validate_probability_audit_execution_certificate(root / names[4], frame, repo) != certificate:
        raise ValueError("regeneration certificate changed during validation")
    if certificate["auditDesignSHA256"] != frozen["auditDesignSHA256"] \
            or certificate["referenceConfigurationSHA256"] != loaded[names[2]][1] \
            or loaded[names[2]][1] != inventory["rawInputFileSHA256"]["configurations"]:
        raise ValueError("regeneration differs from the frozen design or original reference configuration")
    selected_bundles = development_package_bundles(root, loaded[names[3]][0])
    if any(not Path(path).is_file() or Path(path).stat().st_nlink != 1 for path in selected_bundles.values()):
        raise ValueError("regeneration requires independent regular source bundle files")
    _, bundle_binding = read_development_source_bundles(frame, selected_bundles)
    if bundle_binding != inventory["sourceBundleBindingSHA256"]:
        raise ValueError("regeneration source bytes differ from the original campaign")
    producer = development_producer_binding(certificate, bundle_binding)
    current_status = root.stat()
    if (root_status.st_dev, root_status.st_ino) != (current_status.st_dev, current_status.st_ino) \
            or any(read_private(root, path, name) != loaded[name] for name, path in paths.items()):
        raise ValueError("regeneration inputs changed during selection validation")
    identity = {
        "campaignSHA256": campaign["campaignSHA256"],
        "authorizationVerificationSHA256": authorization["verificationSHA256"],
        "frozenAuditDesignSHA256": status["frozenAuditDesignSHA256"],
        "calibrationEvidenceSHA256": status["calibrationEvidenceSHA256"],
        "packageRoot": str(root),
        "packageDevice": root_status.st_dev,
        "packageInode": root_status.st_ino,
        "inputFileSHA256": {name: loaded[name][1] for name in names},
        "producerBinding": producer,
    }
    return root, frame, frozen, identity


def prepare_development_regeneration(private_root: Path, actor: dict) -> dict:
    """Materialize the campaign-owned producer inputs after the signed calibration freeze."""
    if actor.get("role") != "operator":
        raise ValueError("regeneration preparation requires an operator")
    directory = development_campaign_dir(private_root)
    with state_transaction(directory):
        signed, _ = _verified_development_calibration_authorization(private_root)
        if actor.get("actorID") != signed["operatorID"] or actor.get("language") is not None:
            raise ValueError("regeneration preparation requires the authorized named operator")

        repo = Path(__file__).resolve().parents[1]
        campaign, _, _ = _calibration_session_authority(private_root)
        inventory = build_inventory(private_root, repo)
        if campaign["selectedRoot"] != str(private_root.resolve()) \
                or campaign["identity"] != development_campaign_identity(inventory):
            raise ValueError("original development campaign inputs changed")
        frame, calibration_design, source_log, proposal = _development_freeze_proposal_locked(private_root)
        status = _frozen_calibration_status_locked(
            private_root, proposal, frame, calibration_design, source_log,
        )
        if not status["frozen"]:
            raise ValueError("complete the signed calibration freeze before preparing a regeneration")

        package = directory / "regeneration"
        for private_directory in (package, package / "bundles"):
            if private_directory.is_symlink() or (private_directory.exists() and (
                not private_directory.is_dir() or stat.S_IMODE(private_directory.stat().st_mode) != 0o700
            )):
                raise ValueError("development regeneration directory is unsafe")
            private_directory.mkdir(mode=0o700, parents=True, exist_ok=True)

        selection_path = directory / "regeneration-selection.json"
        selected = selection_path.exists() or selection_path.is_symlink()
        if not selected:
            for name in ("machine-reference.json", "scheduled-run-manifest.json", "checkpoint-exports",
                         ".machine-reference-attempt.json"):
                output = development_package_path(package, package / name)
                if output.exists() or output.is_symlink():
                    raise ValueError("prepare and select the regeneration before any producer attempt")

        source_root = private_root.resolve()
        source_frame_path = private_file(source_root, source_root / INPUT_FILES["frame"], "source frame")
        configuration_path = private_file(
            source_root, source_root / INPUT_FILES["configurations"], "reference configurations",
        )
        source_index, _ = read_private(
            source_root, source_root / INPUT_FILES["bundles"], "source bundle index",
        )
        if not isinstance(source_index, dict):
            raise ValueError("source bundle index is malformed")
        source_bundles = {
            document_id: str(private_file(source_root, Path(path), f"bundle {document_id}"))
            for document_id, path in source_index.items()
            if isinstance(document_id, str) and isinstance(path, str)
        }
        if len(source_bundles) != len(source_index):
            raise ValueError("source bundle index is malformed")
        _, source_bundle_binding = read_development_source_bundles(frame, source_bundles)
        if source_bundle_binding != inventory["sourceBundleBindingSHA256"]:
            raise ValueError("source bundle bytes differ from the original campaign")

        frozen_path = directory / "frozen-review-state" / "audit-design.json"
        if frozen_path.is_symlink() or not frozen_path.is_file() or frozen_path.stat().st_nlink != 1:
            raise ValueError("frozen review design is missing or unsafe")
        frozen_bytes = frozen_path.read_bytes()
        frozen = json.loads(frozen_bytes)
        validate_design(frame, frozen)
        if frozen.get("auditDesignSHA256") != status["frozenAuditDesignSHA256"]:
            raise ValueError("frozen review design differs from the signed calibration freeze")

        immutable_private_bytes(package / "source-frame.json", source_frame_path.read_bytes())
        immutable_private_bytes(package / "audit-design.json", frozen_bytes)
        immutable_private_bytes(package / "reference-configurations.json", configuration_path.read_bytes())

        target_bundles = {}
        for position, (document_id, source) in enumerate(sorted(source_bundles.items()), start=1):
            name = Path(source).name
            if not name:
                raise ValueError("development regeneration source bundle name is missing")
            target = package / "bundles" / f"{position:04d}-{name}"
            immutable_private_bytes(target, Path(source).read_bytes())
            target_bundles[document_id] = str(target)
        immutable_private_json(package / "bundle-index.json", target_bundles)

        certificate_path = package / "pre-output-certificate.json"
        if not certificate_path.exists() and not certificate_path.is_symlink():
            certificate = build_probability_audit_preoutput_certificate(
                repo_root=repo,
                frame=frame,
                design=frozen,
                reference_configuration_path=package / "reference-configurations.json",
                rules_path=repo / CONFIRMATORY_ANALYSIS_RULES,
                reservation_inventory_path=repo / CONFIRMATORY_RESERVATION_INVENTORY,
                purpose="developmentLimitedAudit",
                actions=sorted(AUDIT_ACTIONS),
                bind_development_producers=True,
                development_bundle_index=target_bundles,
            )
            immutable_private_json(certificate_path, certificate)

        root, selected_frame, _, identity = _development_regeneration_inputs_locked(private_root)
        certificate, _ = read_private(root, certificate_path, "pre-output certificate")
        validate_probability_audit_execution_certificate(certificate_path, selected_frame, repo)
        result = {
            "prepared": True,
            "stage": "regenerationPrepared",
            "preOutputCertificateSHA256": certificate["certificateSHA256"],
            "producerBinding": identity["producerBinding"],
        }
        if selected:
            index, _ = read_private(root, root / INPUT_FILES["bundles"], "bundle index")
            selection = _validated_campaign_regeneration_selection(
                root, selected_frame, identity, signed, certificate, index,
            )
            result.update(stage="regenerationSelected", selectionSHA256=selection["selectionSHA256"])
        return result


def select_development_regeneration(private_root: Path, actor: dict) -> dict:
    """Record one pre-output package under the campaign lock before inspecting its outputs."""
    if actor["role"] != "operator":
        raise ValueError("regeneration selection requires an operator")
    directory = development_campaign_dir(private_root)
    with state_transaction(directory):
        signed, _ = _verified_development_calibration_authorization(private_root)
        if actor.get("actorID") != signed["operatorID"] or actor.get("language") is not None:
            raise ValueError("regeneration selection requires the authorized named operator")
        root, _, _, identity = _development_regeneration_inputs_locked(private_root)
        path = directory / "regeneration-selection.json"
        if path.is_symlink():
            raise ValueError("regeneration selection record is unsafe")
        if not path.exists():
            for name in ("machine-reference.json", "scheduled-run-manifest.json", "checkpoint-exports",
                         ".machine-reference-attempt.json"):
                output = development_package_path(root, root / name)
                if output.exists():
                    raise ValueError("select the regeneration before any producer attempt")
        elif not path.is_file() or path.stat().st_nlink != 1 or stat.S_IMODE(path.stat().st_mode) != 0o600:
            raise ValueError("regeneration selection record is unsafe")
        record = {
            "schemaVersion": 1, "artifactKind": "developmentRegenerationSelection",
            "role": "development", "operatorID": actor["actorID"], **identity,
        }
        record["selectionSHA256"] = digest(record)
        immutable_private_json(path, record)
        return {"stage": "regenerationSelected", "selectionSHA256": record["selectionSHA256"]}


def _validated_campaign_regeneration_selection(root: Path, frame: dict, identity: dict,
                                                signed: dict, certificate: dict, index: dict) -> dict:
    selection = validate_development_regeneration_selection(
        root, frame, development_package_bundles(root, index), certificate, identity["producerBinding"],
    )
    expected_selection = {
        "schemaVersion": 1, "artifactKind": "developmentRegenerationSelection",
        "role": "development", "operatorID": signed["operatorID"], **identity,
    }
    expected_selection["selectionSHA256"] = digest(expected_selection)
    if selection != expected_selection:
        raise ValueError("regeneration selection differs from the signed campaign")
    return selection


def _development_fidelity_review_package_locked(private_root: Path) -> tuple[Path, dict]:
    """Recompute the exact selected-package evidence a fidelity reviewer must inspect."""
    signed, calibration = _verified_development_calibration_authorization(private_root)
    root, frame, _, identity = _development_regeneration_inputs_locked(private_root)
    repo = Path(__file__).resolve().parents[1]
    certificate, _ = read_private(root, root / INPUT_FILES["certificate"], "certificate")
    index, _ = read_private(root, root / INPUT_FILES["bundles"], "bundle index")
    configurations, _ = read_private(
        root, root / INPUT_FILES["configurations"], "reference configurations",
    )
    selection = _validated_campaign_regeneration_selection(
        root, frame, identity, signed, certificate, index,
    )
    inventory, feasibility = build_inventory_with_feasibility(
        root, repo,
    )
    for name, filename in INPUT_FILES.items():
        if filename in identity["inputFileSHA256"] \
                and inventory["rawInputFileSHA256"][name] != identity["inputFileSHA256"][filename]:
            raise ValueError("fidelity review inventory differs from selected regeneration inputs")

    selected_files = {
        name: {
            "path": str(development_package_path(root, root / filename)),
            "sha256": inventory["rawInputFileSHA256"][name],
        }
        for name, filename in INPUT_FILES.items()
    }
    document_identity = {row["documentID"]: row for row in inventory["documentIdentity"]}
    source_bundles = [
        {
            "documentID": document_id,
            "path": str(development_package_path(root, Path(path))),
            "sha256": document_identity[document_id]["bundleFileSHA256"],
        }
        for document_id, path in sorted(index.items())
    ]
    manifest, _ = read_private(root, root / INPUT_FILES["schedule"], "scheduled run manifest")
    selected_outputs = {
        (row["documentID"], row["mode"]): row for row in inventory["selectedOutputs"]
    }
    scheduled_outputs = []
    for row in sorted(manifest["runs"], key=lambda item: (item["documentID"], item["mode"])):
        selected = selected_outputs[(row["documentID"], row["mode"])]
        evidence = {
            "documentID": row["documentID"], "mode": row["mode"], "status": row["status"],
            "sourceSHA256": row["sourceSHA256"],
        }
        if row["status"] in {"validOutput", "undetermined"}:
            output = development_package_path(root, Path(row["outputPath"]))
            if not output.is_file() or output.stat().st_nlink != 1:
                raise ValueError("fidelity review requires independent scheduled output files")
            evidence.update(path=str(output), sha256=selected["outputSHA256"])
        scheduled_outputs.append(evidence)

    reference_resource_identities, reference_resource_files = reference_resource_evidence(configurations)
    if reference_resource_identities != inventory["referenceResources"]:
        raise ValueError("reference resources changed during fidelity review capture")
    audit_hashes = {relative: sha(repo / relative) for relative in AUDIT_HARNESS_FILES}
    audit_aggregate = digest(audit_hashes)
    if audit_aggregate != inventory["currentEnvironment"]["combinedHarnessSHA256"]:
        raise ValueError("combined audit harness changed during fidelity review capture")
    audit_harness = {
        "aggregateSHA256": audit_aggregate,
        "matchesHistoricalProducer": (
            audit_aggregate == inventory["historicalProducer"]["combinedHarnessSHA256"]
        ),
        "files": [
            {
                "relativePath": relative,
                "path": str((repo / relative).resolve()),
                "sha256": audit_hashes[relative],
            }
            for relative in AUDIT_HARNESS_FILES
        ],
    }
    checkpoint_harnesses = {}
    for checkpoint in ("A", "B", "C"):
        aggregate, files = checkpoint_harness_evidence(repo, checkpoint)
        if aggregate != inventory["currentEnvironment"]["checkpointHarnessSHA256"][checkpoint]:
            raise ValueError("checkpoint audit harness changed during fidelity review capture")
        checkpoint_harnesses[checkpoint] = {
            "aggregateSHA256": aggregate,
            "matchesHistoricalProducer": (
                aggregate == inventory["historicalProducer"]["checkpointHarnessSHA256"][checkpoint]
            ),
            "files": [
                {
                    "relativePath": path.relative_to(repo).as_posix(),
                    "path": str(path.resolve()),
                    "sha256": checksum,
                }
                for path, checksum in files
            ],
        }

    raw = inventory["rawInputFileSHA256"]
    precision = inventory["selectedPrecisionBinding"]
    signoff_bindings = {
        "frameSHA256": inventory["frameSHA256"],
        "auditDesignSHA256": inventory["auditDesignSHA256"],
        "referenceConfigurationFileSHA256": raw["configurations"],
        "referenceFileSHA256": raw["reference"],
        "referenceOutputSHA256": inventory["referenceOutputSHA256"],
        "scheduledRunManifestSHA256": inventory["scheduledRunManifestSHA256"],
        "scheduledRunManifestFileSHA256": raw["schedule"],
        "selectedOutputSHA256": inventory["selectedOutputSHA256"],
        "sourceBundleBindingSHA256": inventory["sourceBundleBindingSHA256"],
        "referenceResourcesBindingSHA256": precision["referenceResourcesBindingSHA256"],
        "originalProducerCertificateFileSHA256": raw["certificate"],
        "originalProducerCertificateSHA256": inventory["originalProducerCertificateSHA256"],
        "selectedPrecisionBindingSHA256": precision["selectedPrecisionBindingSHA256"],
    }
    package = {
        "schemaVersion": 1,
        "artifactKind": "developmentFidelityIntegrityReviewPackage",
        "role": "development",
        "sampledScope": "sampledTextAndIndex",
        "selectionSHA256": selection["selectionSHA256"],
        "operatorID": signed["operatorID"],
        "independentVerifierID": signed["independentVerifierID"],
        "trustedVerifierKeySHA256": calibration["trustedVerifierKeySHA256"],
        "selectedFiles": selected_files,
        "sourceBundles": source_bundles,
        "documentIdentity": inventory["documentIdentity"],
        "scheduledOutputs": scheduled_outputs,
        "referenceResources": inventory["referenceResources"],
        "referenceResourceFiles": reference_resource_files,
        "historicalProducer": inventory["historicalProducer"],
        "currentEnvironment": inventory["currentEnvironment"],
        "currentHarnessFiles": {
            "combined": audit_harness,
            "checkpointExports": checkpoint_harnesses,
        },
        "designPrecisionPreflight": inventory["designPrecisionPreflight"],
        "selectedPrecisionBinding": precision,
        "feasibility": feasibility,
        "currentGaps": inventory["gaps"],
        "requiredSignoffBindings": signoff_bindings,
        "reviewRequirements": {
            "validationOwnerEvidenceRequired": True,
            "independentVerifierEvidenceRequired": True,
            "validationOwnerMustDifferFromIndependentVerifier": True,
            "independentVerifierSignatureRequired": True,
        },
        "releaseEvidenceAuthorized": False,
    }
    package["reviewPackageSHA256"] = digest(package)
    return root, package


def prepare_development_fidelity_review(private_root: Path, actor: dict) -> dict:
    """Persist the deterministic review package without creating human approval evidence."""
    if actor.get("role") != "operator":
        raise ValueError("fidelity review preparation requires an operator")
    directory = development_campaign_dir(private_root)
    with state_transaction(directory):
        signed, _ = _verified_development_calibration_authorization(private_root)
        if actor.get("actorID") != signed["operatorID"] or actor.get("language") is not None:
            raise ValueError("fidelity review preparation requires the authorized named operator")
        root, package = _development_fidelity_review_package_locked(private_root)
        path = root / "fidelity-integrity-review-package.json"
        immutable_private_json(path, package)
        if path.stat().st_nlink != 1 or stat.S_IMODE(path.stat().st_mode) != 0o600:
            raise ValueError("published fidelity review package is unsafe")
        return {
            "stage": "fidelityReviewPrepared",
            "reviewPackagePath": str(path),
            "reviewPackageSHA256": package["reviewPackageSHA256"],
            "currentGaps": package["currentGaps"],
            "requiredSignoffBindings": package["requiredSignoffBindings"],
            "releaseEvidenceAuthorized": False,
        }


def _current_development_fidelity_review_package_locked(private_root: Path) -> dict:
    root, expected = _development_fidelity_review_package_locked(private_root)
    path = private_file(root, root / "fidelity-integrity-review-package.json", "fidelity review package")
    if path.stat().st_nlink != 1 or stat.S_IMODE(path.stat().st_mode) != 0o600:
        raise ValueError("fidelity review package is unsafe")
    current = json.loads(path.read_bytes())
    if current != expected:
        raise ValueError("fidelity review package differs from the current selected regeneration")
    return current


def _development_probability_proposal_locked(private_root: Path, signoff: Path,
                                             signature: Path) -> tuple[dict, Path]:
    """Recompute the admission proposal from the selected, independently verified package."""
    directory = development_campaign_dir(private_root)
    signed, calibration = _verified_development_calibration_authorization(private_root)
    root, frame, design, identity = _development_regeneration_inputs_locked(private_root)
    certificate, _ = read_private(root, root / INPUT_FILES["certificate"], "certificate")
    index, _ = read_private(root, root / INPUT_FILES["bundles"], "bundle index")
    selection = _validated_campaign_regeneration_selection(root, frame, identity, signed, certificate, index)
    if set(certificate["actionAuthorization"]) != {
        "humanProbabilityReview", "machineReference", "checkpointExports", "analysis",
    }:
        raise ValueError("probability admission requires the complete producer action authorization")
    locator, _ = read_private(directory, directory / "calibration-authorization-locator.json", "calibration locator")
    verifier_key = Path(locator["verifierKeyPath"])
    if locator["trustedVerifierKeySHA256"] != calibration["trustedVerifierKeySHA256"]:
        raise ValueError("probability verifier key differs from calibration authority")
    if verifier_key.resolve().is_relative_to(private_root.resolve()):
        raise ValueError("probability verifier key must be pinned outside private inputs")
    signoff = private_file(root, signoff, "fidelity signoff")
    signature = private_file(root, signature, "fidelity signature")
    if any(path.stat().st_nlink != 1 for path in (signoff, signature)):
        raise ValueError("probability admission requires independent signoff files")
    inventory, feasibility = build_inventory_with_feasibility(
        root, Path(__file__).resolve().parents[1], signoff=signoff, signature=signature,
        verifier_key=verifier_key, trusted_key_sha=calibration["trustedVerifierKeySHA256"],
    )
    for name, filename in INPUT_FILES.items():
        if filename in identity["inputFileSHA256"] and inventory["rawInputFileSHA256"][name] != identity["inputFileSHA256"][filename]:
            raise ValueError("inventory differs from the selected regeneration inputs")
    validation = inventory["independentValidation"]
    if inventory["gaps"] or validation["status"] != "independentlyVerified" \
            or validation["independentVerifierID"] != signed["independentVerifierID"]:
        raise ValueError("probability admission requires current independent fidelity and integrity approval")
    if feasibility["status"] != "provisionalMachineOnly" or feasibility["humanGoldUsed"] is not False \
            or feasibility["releaseEvidenceAuthorized"] is not False:
        raise ValueError("probability admission requires outcome-free development feasibility")
    # The sealed evidence has already passed current source-journal and import validation.
    evidence, _ = read_private(directory, directory / "calibration-evidence-source.json", "sealed calibration")
    if evidence["calibrationEvidenceSHA256"] != identity["calibrationEvidenceSHA256"] or evidence != imported_calibration(directory / "frozen-review-state"):
        raise ValueError("probability staffing differs from frozen calibration evidence")
    source_log = evidence["sourceHumanLabelLog"]
    staff = qualified_staff(signed, source_log)
    proposal = {
        "schemaVersion": 1, "artifactKind": "developmentProbabilityAdmissionProposal",
        "role": "development", "action": "humanProbabilityReview",
        "campaignSHA256": identity["campaignSHA256"],
        "calibrationAuthorizationVerificationSHA256": calibration["verificationSHA256"],
        "calibrationEvidenceSHA256": identity["calibrationEvidenceSHA256"],
        "frozenAuditDesignSHA256": design["auditDesignSHA256"],
        "selectionSHA256": selection["selectionSHA256"],
        "producerBinding": identity["producerBinding"],
        "inventorySHA256": inventory["inventorySHA256"],
        "feasibilitySHA256": feasibility["developmentMachineFeasibilitySHA256"],
        "feasibility": feasibility,
        "independentValidation": validation,
        "operatorID": signed["operatorID"],
        "independentVerifierID": signed["independentVerifierID"],
        "validationOwnerID": validation["validationOwnerID"],
        "trustedVerifierKeySHA256": calibration["trustedVerifierKeySHA256"],
        "qualifiedStaff": staff,
    }
    proposal["proposalSHA256"] = digest(proposal)
    return proposal, verifier_key


def development_probability_proposal(private_root: Path, signoff: Path, signature: Path) -> dict:
    with state_transaction(development_campaign_dir(private_root)):
        proposal, _ = _development_probability_proposal_locked(private_root, signoff, signature)
        return proposal


def _development_probability_admission_locked(private_root: Path, signoff: Path,
                                              signoff_signature: Path, authorization: Path,
                                              signature: Path) -> dict:
    root = private_root.resolve()
    regeneration = development_campaign_dir(private_root) / "regeneration"
    paths = {
        "signoffPath": private_file(regeneration, signoff, "fidelity signoff"),
        "signoffSignaturePath": private_file(regeneration, signoff_signature, "fidelity signature"),
        "authorizationPath": private_file(root, authorization, "probability authorization"),
        "signaturePath": private_file(root, signature, "probability signature"),
    }
    if any(path.stat().st_nlink != 1 for path in paths.values()):
        raise ValueError("probability admission requires independent evidence files")
    proposal, key = _development_probability_proposal_locked(
        private_root, paths["signoffPath"], paths["signoffSignaturePath"],
    )
    verification = verify_probability_authorization(
        root, proposal, paths["authorizationPath"], paths["signaturePath"], key,
    )
    record = {
        "schemaVersion": 1, "artifactKind": "developmentProbabilityAdmission",
        "role": "development", "proposal": proposal, "verification": verification,
        "evidencePaths": {name: str(path) for name, path in paths.items()},
    }
    record["admissionSHA256"] = digest(record)
    return record


def admit_development_probability(private_root: Path, signoff: Path, signoff_signature: Path,
                                  authorization: Path, signature: Path) -> dict:
    directory = development_campaign_dir(private_root)
    with state_transaction(directory):
        record = _development_probability_admission_locked(
            private_root, signoff, signoff_signature, authorization, signature,
        )
        path = directory / "probability-admission.json"
        if path.exists() and path.stat().st_nlink != 1:
            raise ValueError("existing probability admission is unsafe")
        immutable_private_json(path, record)
        if path.stat().st_nlink != 1:
            raise ValueError("published probability admission is unsafe")
        return record


def _current_development_probability_admission_locked(private_root: Path) -> dict:
    directory = development_campaign_dir(private_root)
    path = directory / "probability-admission.json"
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1 \
            or stat.S_IMODE(path.stat().st_mode) != 0o600:
        raise ValueError("current signed probability admission is missing or unsafe")
    record, _ = read_private(directory, path, "probability admission")
    paths = record.get("evidencePaths")
    names = ("signoffPath", "signoffSignaturePath", "authorizationPath", "signaturePath")
    if not isinstance(paths, dict) or set(paths) != set(names) or any(
        not isinstance(paths[name], str) or not Path(paths[name]).is_absolute() for name in names
    ):
        raise ValueError("probability admission has invalid evidence locators")
    current = _development_probability_admission_locked(private_root, *(Path(paths[name]) for name in names))
    if current != record:
        raise ValueError("probability admission differs from current independently verified evidence")
    return current


def current_development_probability_admission(private_root: Path) -> dict:
    with state_transaction(development_campaign_dir(private_root)):
        return _current_development_probability_admission_locked(private_root)


def _probability_session_records(directory: Path) -> list[dict]:
    path = directory / "probability-actor-sessions.json"
    if not path.exists() and not path.is_symlink():
        return []
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1 \
            or stat.S_IMODE(path.stat().st_mode) != 0o600:
        raise ValueError("probability actor session store is unsafe")
    records = json.loads(path.read_text(encoding="utf-8"))
    fields = {"schemaVersion", "artifactKind", "campaignSHA256", "admissionSHA256",
              "sessionSHA256", "actorID", "role", "language", "issuedAtEpoch",
              "expiresAtEpoch", "sessionRecordSHA256"}
    if not isinstance(records, list):
        raise ValueError("probability actor session store is invalid")
    seen = set()
    for row in records:
        if not isinstance(row, dict) or set(row) != fields \
                or row["schemaVersion"] != 1 \
                or row["artifactKind"] != "developmentProbabilityActorSession" \
                or row["sessionRecordSHA256"] != digest({
                    key: value for key, value in row.items() if key != "sessionRecordSHA256"
                }) or not isinstance(row["sessionSHA256"], str) \
                or len(row["sessionSHA256"]) != 64 \
                or any(char not in "0123456789abcdef" for char in row["sessionSHA256"]) \
                or type(row["issuedAtEpoch"]) is not int or type(row["expiresAtEpoch"]) is not int \
                or not 1 <= row["expiresAtEpoch"] - row["issuedAtEpoch"] <= 3600 \
                or row["sessionSHA256"] in seen:
            raise ValueError("probability actor session store failed integrity validation")
        seen.add(row["sessionSHA256"])
    return records


def _probability_session_assignment(admission: dict, actor: dict) -> bool:
    return {key: actor[key] for key in ("actorID", "role", "language")} in admission["verification"]["assignments"]


def issue_development_probability_actor_session(private_root: Path, actor_id: str,
                                                role: str, language: str, *,
                                                lifetime_seconds: int = 900) -> str:
    if type(lifetime_seconds) is not int or not 1 <= lifetime_seconds <= 3600:
        raise ValueError("actor session lifetime must be between 1 and 3600 seconds")
    directory = development_campaign_dir(private_root)
    if not directory.is_dir():
        raise ValueError("current signed probability admission is missing or unsafe")
    with state_transaction(directory):
        admission = _current_development_probability_admission_locked(private_root)
        actor = {"actorID": actor_id, "role": role, "language": language}
        if not _probability_session_assignment(admission, actor):
            raise ValueError("actor role or language was not assigned by signed probability authorization")
        records = _probability_session_records(directory)
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        record = {
            "schemaVersion": 1, "artifactKind": "developmentProbabilityActorSession",
            "campaignSHA256": admission["proposal"]["campaignSHA256"],
            "admissionSHA256": admission["admissionSHA256"],
            "sessionSHA256": hashlib.sha256(token.encode("ascii")).hexdigest(),
            **actor, "issuedAtEpoch": now, "expiresAtEpoch": now + lifetime_seconds,
        }
        record["sessionRecordSHA256"] = digest(record)
        records = [row for row in records if row["expiresAtEpoch"] > now]
        records.append(record)
        atomic_private_json(directory / "probability-actor-sessions.json", records)
        return token


def _development_probability_actor_grant_locked(private_root: Path, token: str) -> tuple[dict, dict] | None:
    if not isinstance(token, str) or not 32 <= len(token) <= 128 or not token.isascii():
        return None
    records = _probability_session_records(development_campaign_dir(private_root))
    expected = hashlib.sha256(token.encode("ascii")).hexdigest()
    now = int(time.time())
    for row in records:
        if secrets.compare_digest(row["sessionSHA256"], expected) \
                and row["issuedAtEpoch"] <= now < row["expiresAtEpoch"]:
            admission = _current_development_probability_admission_locked(private_root)
            if row["admissionSHA256"] == admission["admissionSHA256"] \
                    and row["campaignSHA256"] == admission["proposal"]["campaignSHA256"] \
                    and _probability_session_assignment(admission, row) \
                    and time.time() < row["expiresAtEpoch"]:
                return ({key: row[key] for key in ("actorID", "role", "language", "expiresAtEpoch")}, admission)
    return None


def _development_probability_actor_session_locked(private_root: Path, token: str) -> dict | None:
    grant = _development_probability_actor_grant_locked(private_root, token)
    return grant[0] if grant is not None else None


def development_probability_actor_session(private_root: Path, token: str) -> dict | None:
    directory = development_campaign_dir(private_root)
    if not directory.is_dir():
        return None
    with state_transaction(directory):
        return _development_probability_actor_session_locked(private_root, token)


def _development_first_pass_mutation(private_root: Path, token: str, operation: str,
                                     value: dict) -> dict:
    return _development_review_mutation(private_root, token, operation, value, phase="first")


def _development_second_review_mutation(private_root: Path, token: str, operation: str,
                                         value: dict) -> dict:
    return _development_review_mutation(private_root, token, operation, value, phase="second")


def _development_adjudication_mutation(private_root: Path, token: str, operation: str,
                                       value: dict) -> dict:
    return _development_review_mutation(private_root, token, operation, value, phase="adjudicator")


def _development_review_mutation(private_root: Path, token: str, operation: str,
                                 value: dict, *, phase: str | None = None) -> dict:
    """Admission-bound blind review, deriving the phase from the signed grant."""
    fields = {
        "claim": set(),
        "renew": {"assignmentID"},
        "pause": {"assignmentID"},
        "submit": {"assignmentID", "itemID", "action", "lemma", "pos", "reason"},
    }
    if operation not in fields or not isinstance(value, dict) or set(value) - fields[operation]:
        raise ValueError("invalid guided review request fields")
    if operation != "claim" and (not isinstance(value.get("assignmentID"), str)
                                  or not value["assignmentID"]):
        raise ValueError("guided first-pass operation requires an assignment ID")
    if operation == "submit" and any(not isinstance(field, str) for field in value.values()):
        raise ValueError("guided first-pass response fields must be strings")

    directory = development_campaign_dir(private_root)
    if not directory.is_dir():
        raise ValueError(f"{phase}-pass work requires a signed {phase} reviewer session")
    with state_transaction(directory):
        grant = _development_probability_actor_grant_locked(private_root, token)
        if grant is None or (phase is not None and grant[0]["role"] != phase):
            raise ValueError(f"{phase}-pass work requires a signed {phase} reviewer session")
        actor, admission = grant
        phase = actor["role"]
        root, frame, design, _ = _development_regeneration_inputs_locked(private_root)
        ranges = guided_context_ranges(root, frame)
        state_dir = directory / "frozen-review-state"
        reviewer_id, language = actor["actorID"], actor["language"]
        with state_transaction(state_dir):
            now = time.time()
            deadline = actor["expiresAtEpoch"]
            if now >= deadline:
                raise ValueError("review authority expired")
            _require_review_collection_open(state_dir)
            if guided_reviewer_registration(state_dir, reviewer_id, language) is None or not reviewer_is_qualified(
                state_dir, reviewer_id, language, frame_sha256=frame["frameSHA256"],
                audit_design_sha256=design["auditDesignSHA256"],
            ):
                raise ValueError(f"{phase} reviewer lacks the imported language qualification")
            first, journal = _guided_first_pass_evidence(frame, design, state_dir, admission, now)
            closure = _guided_first_pass_closure_record(frame, design, state_dir, admission, first, journal, now=now)
            if phase == "first" and closure is not None and operation != "submit":
                raise ValueError("first-pass roster is sealed")
            if phase != "first" and closure is None:
                raise ValueError("second review requires guarded first-pass closure" if phase == "second" else "adjudication requires guarded first-pass closure")
            if phase == "adjudicator":
                if _settle_review_assignments(state_dir, design, now, "second") or {
                    row["itemID"] for row in _phase_responses(state_dir, "second")
                } != set(closure["firstPassRosterSeal"]["secondReviewItemIDs"]):
                    raise ValueError("adjudication requires completed independent review")
            if phase == "second" and operation != "submit" and _review_assignments(state_dir, "adjudicator")[0]:
                raise ValueError("independent review is closed by adjudication")
            if operation == "claim":
                result = _claim_review_item_locked(
                    frame, design, state_dir, reviewer_id, now,
                    _settle_review_assignments(state_dir, design, now, phase),
                    resume=True, authority_deadline=deadline, phase=phase,
                )
                if result["item"] is not None:
                    item = result["item"]
                    if item["language"] != language:
                        raise ValueError("assigned item differs from signed language")
                    location, length = ranges[item["itemID"]]
                    result["item"] = {**item, "contextUtf16Location": location, "contextUtf16Length": length}
                return result

            assignment_id = value["assignmentID"]
            claims, _ = _review_assignments(state_dir, phase)
            claim = claims.get(assignment_id)
            if claim is None or claim["reviewerID"] != reviewer_id \
                    or claim["frameSHA256"] != frame["frameSHA256"] \
                    or claim["auditDesignSHA256"] != design["auditDesignSHA256"] \
                    or blind_item(frame, claim["itemID"])["language"] != language \
                    or claim["itemID"] not in ranges:
                raise ValueError(f"{phase}-pass assignment does not belong to the signed scope")
            if operation == "renew":
                return _renew_review_assignment_locked(
                    state_dir, design, reviewer_id, assignment_id, now,
                    authority_deadline=deadline, phase=phase,
                )
            if operation == "pause":
                if phase == "first":
                    record_timer_event.__wrapped__(state_dir, design, reviewer_id, "pause",
                                                   epoch_seconds=now, assignment_id=assignment_id)
                else:
                    active = _settle_review_assignments(state_dir, design, now, phase)
                    if assignment_id not in active:
                        raise ValueError("second-pass assignment is stale or expired")
                    _pause_reviewer_locked(state_dir, design, reviewer_id, now, "reviewerSessionChanged",
                                           assignment_id=assignment_id)
                    append_jsonl(_assignment_journal(state_dir, phase), {
                        "assignmentID": assignment_id, "action": "release", "epochSeconds": now,
                        "reason": "reviewerSessionChanged", "recordedAtUTC": utc_now(),
                    })
                return {"paused": True}
            response = {key: field for key, field in value.items() if key != "assignmentID"}
            response.update(reviewerID=reviewer_id, queue="probability", **{"pass": phase})
            # A submission closes its lease and timer. The next prompt requires a new claim.
            return _submit_review_assignment_locked(
                frame, design, state_dir, response, assignment_id, now, phase=phase,
            )


def _guided_first_pass_evidence(frame: dict, design: dict, state_dir: Path,
                                admission: dict, now: float) -> tuple[list[dict], list[dict]]:
    return _guided_assignment_evidence(frame, design, state_dir, admission, now,
                                       "first", design["reviewOrder"])


def _guided_assignment_evidence(frame: dict, design: dict, state_dir: Path,
                                admission: dict, now: float, phase: str,
                                item_ids: list[str], *, cutoff: float = 0.0) -> tuple[list[dict], list[dict]]:
    """Validate signed scope and durable assignment provenance before any guided write."""
    allowed = {row["actorID"]: row["language"] for row in admission["verification"]["assignments"]
               if row["role"] == phase}
    languages = {item: doc["language"] for item, (doc, _) in item_index(frame).items()
                 if item in item_ids}
    phase_responses = _phase_responses(state_dir, phase)
    ids = [row["itemID"] for row in phase_responses]
    if phase == "first":
        first_pass_roster_seal(design, ids)
    elif len(ids) != len(set(ids)):
        raise ValueError(f"duplicate {phase} review response")

    def in_scope(row: dict) -> bool:
        return (row.get("reviewerID") in allowed and row.get("itemID") in languages
                and allowed[row["reviewerID"]] == languages[row["itemID"]]
                and row.get("frameSHA256") == frame["frameSHA256"]
                and row.get("auditDesignSHA256") == design["auditDesignSHA256"])

    if any(not in_scope(row) for row in phase_responses):
        raise ValueError(f"{phase}-pass response differs from signed scope")
    responses = {row["itemID"]: row for row in phase_responses}
    path = _assignment_journal(state_dir, phase)
    if path.is_symlink() or (path.exists() and (
        not path.is_file() or path.stat().st_nlink != 1 or stat.S_IMODE(path.stat().st_mode) != 0o600
    )):
        raise ValueError(f"unsafe guided {phase}-pass assignment journal")
    journal = read_jsonl(path)
    claims, active, completed = {}, {}, set()
    last_epoch = cutoff
    for event in journal:
        assignment_id, action, epoch = event["assignmentID"], event["action"], event["epochSeconds"]
        if not isinstance(assignment_id, str) or not assignment_id or type(epoch) not in (int, float) \
                or not math.isfinite(epoch) or not last_epoch <= epoch <= now:
            raise ValueError(f"invalid guided {phase}-pass assignment journal")
        last_epoch = epoch
        if action == "claim":
            if assignment_id in claims or not in_scope(event) or "predecessorAssignmentID" in event \
                    or event["itemID"] in completed or any(
                        claim["itemID"] == event["itemID"] or claim["reviewerID"] == event["reviewerID"]
                        for claim in active.values()):
                raise ValueError(f"{phase}-pass assignment differs from signed scope or exclusive roster")
            claims[assignment_id] = event
            active[assignment_id] = dict(event)
        elif assignment_id not in active or action not in {"renew", "release", "complete"}:
            raise ValueError(f"invalid guided {phase}-pass assignment transition")
        if action == "renew" and epoch >= active[assignment_id]["expiresEpochSeconds"]:
            raise ValueError(f"expired guided {phase}-pass assignment renewal")
        if action in {"claim", "renew"}:
            expires = event["expiresEpochSeconds"]
            if type(expires) not in (int, float) or not math.isfinite(expires) \
                    or not epoch < expires <= epoch + FIRST_PASS_LEASE_SECONDS \
                    or expires > claims[assignment_id]["epochSeconds"] + design["sessionLimitSeconds"]:
                raise ValueError(f"invalid guided {phase}-pass assignment expiry")
            active[assignment_id]["expiresEpochSeconds"] = expires
        elif action in {"release", "complete"}:
            claim = active.pop(assignment_id)
            if action == "complete":
                response = responses.get(claim["itemID"])
                if response is None or response["reviewerID"] != claim["reviewerID"] \
                        or event.get("submissionSHA256") != digest(response):
                    raise ValueError(f"{phase}-pass assignment completion does not bind its response")
                completed.add(claim["itemID"])
    recoverable = {claim["itemID"] for claim in active.values()
                   if claim["itemID"] in responses
                   and responses[claim["itemID"]]["reviewerID"] == claim["reviewerID"]}
    if set(responses) != completed | recoverable:
        raise ValueError(f"{phase}-pass response lacks a durable assignment")
    return phase_responses, journal


def _first_pass_stop_reason(design: dict, count: int, timer: dict) -> str:
    if timer["activeReviewers"]:
        raise ValueError("first-pass roster has active reviewer timers")
    if count == len(design["reviewOrder"]):
        return "queueExhausted"
    if timer["capReached"]:
        return "personTimeCapReached"
    if not _reserve_allows_next(design, count, timer["personSeconds"]):
        return "frozenReserveReached"
    raise ValueError("first-pass queue can still accept registered items")


def _first_pass_closure_value(design: dict, admission: dict, first: list[dict],
                              journal: list[dict], timers: list[dict], cutoff: float) -> dict:
    if type(cutoff) not in (int, float) or not math.isfinite(cutoff) \
            or any(type(event["epochSeconds"]) not in (int, float)
                   or not math.isfinite(event["epochSeconds"]) or event["epochSeconds"] > cutoff
                   for event in timers + journal):
        raise ValueError("invalid first-pass closure cutoff")
    roster = first_pass_roster_seal(design, [row["itemID"] for row in first])
    timer = review_timer_summary(timers, design, now=cutoff)
    reason = _first_pass_stop_reason(design, len(first), timer)
    value = {
        "schemaVersion": 1, "artifactKind": "developmentFirstPassClosure",
        "campaignSHA256": admission["proposal"]["campaignSHA256"],
        "admissionSHA256": admission["admissionSHA256"],
        "auditDesignSHA256": design["auditDesignSHA256"],
        "operatorID": admission["proposal"]["operatorID"],
        "cutoffEpochSeconds": cutoff, "reason": reason,
        "firstPassRosterSeal": roster, "firstPassResponsesSHA256": digest(first),
        "assignmentJournalSHA256": digest(journal),
        "timerEventCount": len(timers), "timerEventsSHA256": digest(timers),
        "timerSummary": timer,
        "unsubmittedItemIDs": [item for item in design["reviewOrder"]
                               if item not in roster["firstPassItemIDs"]],
    }
    value["closureSHA256"] = digest(value)
    return value


def _guided_first_pass_closure_record(frame: dict, design: dict, state_dir: Path,
                                     admission: dict, first: list[dict], journal: list[dict],
                                     *, now: float, recover: bool = False) -> dict | None:
    path = state_dir / "first-pass-closure.json"
    roster_path = state_dir / "first-pass-roster-seal.json"
    if not path.exists() and not path.is_symlink():
        if roster_path.exists() or roster_path.is_symlink():
            raise ValueError("first-pass roster lacks guarded closure evidence")
        if read_jsonl(state_dir / "submissions.jsonl") != first or read_jsonl(state_dir / "adjudications.jsonl") \
                or any(_assignment_journal(state_dir, phase).exists() for phase in ("second", "adjudicator")):
            raise ValueError("unexpected evidence before first-pass closure")
        snapshot = _human_label_snapshot(frame, design, state_dir,
                                         first_pass_roster_seal(design, [row["itemID"] for row in first]),
                                         now=now)
        calibration = snapshot["calibrationEvidence"]["sourceHumanLabelLog"]["timerEvents"]
        allowed = {row["actorID"] for row in admission["verification"]["assignments"] if row["role"] == "first"}
        if any(event["reviewerID"] not in allowed or type(event["epochSeconds"]) not in (int, float)
               or not math.isfinite(event["epochSeconds"]) or event["epochSeconds"] > now
               for event in snapshot["timerEvents"][len(calibration):]):
            raise ValueError("first-pass timer events differ from signed scope")
        active = _first_pass_assignments(state_dir)[1]
        if not set(snapshot["timerSummary"]["activeReviewers"]) <= {claim["reviewerID"] for claim in active.values()}:
            raise ValueError("first-pass timer lacks an active assignment")
        return None
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1 \
            or stat.S_IMODE(path.stat().st_mode) != 0o600:
        raise ValueError("guarded first-pass closure is unsafe")
    receipt = json.loads(path.read_text(encoding="utf-8"))
    timers = read_jsonl(state_dir / "timer-events.jsonl")
    count, cutoff = receipt.get("timerEventCount"), receipt.get("cutoffEpochSeconds")
    if type(count) is not int or not 0 <= count <= len(timers) \
            or type(cutoff) not in (int, float) or not cutoff <= now \
            or _first_pass_assignments(state_dir)[1]:
        raise ValueError("invalid guarded first-pass closure history")
    expected = _first_pass_closure_value(design, admission, first, journal, timers[:count], cutoff)
    if receipt != expected:
        raise ValueError("guarded first-pass closure differs from recorded evidence")
    roster = receipt["firstPassRosterSeal"]
    _human_label_snapshot(frame, design, state_dir, roster, now=now)
    if not roster_path.exists() and not roster_path.is_symlink():
        if not recover:
            raise ValueError("guarded first-pass closure requires operator recovery")
        immutable_private_json(roster_path, roster)
    if roster_path.is_symlink() or not roster_path.is_file() or roster_path.stat().st_nlink != 1 \
            or stat.S_IMODE(roster_path.stat().st_mode) != 0o600 \
            or json.loads(roster_path.read_text(encoding="utf-8")) != roster:
        raise ValueError("first-pass roster differs from guarded closure")
    _guided_later_review_evidence(frame, design, state_dir, admission, receipt, now)
    return receipt


def _guided_later_review_evidence(frame: dict, design: dict, state_dir: Path,
                                  admission: dict, closure: dict, now: float) -> None:
    roster = closure["firstPassRosterSeal"]["secondReviewItemIDs"]
    second, second_journal = _guided_assignment_evidence(
        frame, design, state_dir, admission, now, "second", roster,
        cutoff=closure["cutoffEpochSeconds"],
    )
    if any(row.get("queue") != "probability" for row in read_jsonl(state_dir / "submissions.jsonl")):
        raise ValueError("unexpected post-freeze diagnostic evidence")
    first = {row["itemID"]: row for row in _phase_responses(state_dir, "first")}
    disagreements = [row["itemID"] for row in second
                     if human_response_key(first[row["itemID"]]) != human_response_key(row)]
    second_claims, second_active = _review_assignments(state_dir, "second")
    cutoff = second_journal[-1]["epochSeconds"] if second_journal else closure["cutoffEpochSeconds"]
    adjudications, adjudication_journal = _guided_assignment_evidence(
        frame, design, state_dir, admission, now, "adjudicator", disagreements, cutoff=cutoff,
    )
    adjudicator_claims, adjudicator_active = _review_assignments(state_dir, "adjudicator")
    if (adjudications or adjudication_journal) and (second_active or {row["itemID"] for row in second} != set(roster)):
        raise ValueError("adjudication requires completed independent review")
    first_claims, _ = _review_assignments(state_dir, "first")
    if (set(second_claims) & set(adjudicator_claims)
            or set(first_claims) & (set(second_claims) | set(adjudicator_claims))):
        raise ValueError("review assignment identity reused across phases")
    events = read_jsonl(state_dir / "timer-events.jsonl")[closure["timerEventCount"]:]
    if any(event.get("assignmentID") not in second_claims and event.get("assignmentID") not in adjudicator_claims
           for event in events):
        raise ValueError("later-review timer lacks a valid assigned interval")
    for phase, claims, journal, responses in (
        ("second", second_claims, second_journal, second),
        ("adjudicator", adjudicator_claims, adjudication_journal, adjudications),
    ):
        _validate_later_review_timers(
            state_dir, design, closure, now, journal, phase, responses,
            events=[event for event in events if event.get("assignmentID") in claims],
            active_reviewers={claim["reviewerID"] for claim in
                              (*second_active.values(), *adjudicator_active.values())},
        )


def _validate_later_review_timers(state_dir: Path, design: dict, closure: dict, now: float,
                                  journal: list[dict], phase: str, responses: list[dict], *,
                                  events: list[dict] | None = None,
                                  active_reviewers: set[str] | None = None) -> None:
    if events is None:
        events = read_jsonl(state_dir / "timer-events.jsonl")[closure["timerEventCount"]:]
    claims, active = _review_assignments(state_dir, phase)
    if active_reviewers is None:
        active_reviewers = {claim["reviewerID"] for claim in active.values()}
    starts, pauses = set(), {}
    bounds = dict(claims)
    closed, renewed = {}, {}
    for event in journal:
        if event["action"] == "renew":
            renewed[event["assignmentID"]] = event["epochSeconds"]
            bounds[event["assignmentID"]] = {**bounds[event["assignmentID"]],
                                              "expiresEpochSeconds": event["expiresEpochSeconds"]}
        elif event["action"] in {"complete", "release"}:
            closed[event["assignmentID"]] = event["epochSeconds"]
    for event in events:
        assignment_id = event.get("assignmentID")
        claim = bounds.get(assignment_id)
        epoch = event["epochSeconds"]
        if claim is None or event["reviewerID"] != claim["reviewerID"] \
                or type(epoch) not in (int, float) or not math.isfinite(epoch) \
                or not claim["epochSeconds"] <= epoch <= min(
                    now, claim["expiresEpochSeconds"], closed.get(assignment_id, now)
                ):
            raise ValueError("independent-review timer lacks a valid assigned interval")
        if event["action"] == "start" and assignment_id not in starts and epoch == claim["epochSeconds"]:
            starts.add(assignment_id)
        elif event["action"] == "pause" and assignment_id in starts and assignment_id not in pauses \
                and epoch >= renewed.get(assignment_id, claim["epochSeconds"]):
            pauses[assignment_id] = epoch
        else:
            raise ValueError("invalid independent-review timer transition")
    by_item = {row["itemID"]: row for row in responses}
    completions = {event["assignmentID"] for event in journal if event["action"] == "complete"}
    accepted_assignments = completions | {key for key, claim in active.items() if claim["itemID"] in by_item}
    if not accepted_assignments <= starts:
        raise ValueError("independent-review response lacks an assignment timer")
    # The response preserves UTC at microsecond precision. Match it to the
    # assignment interval and its exact stop, allowing only timestamp rounding.
    for key in accepted_assignments:
        claim = bounds[key]
        accepted_at = _review_acceptance_epoch(by_item[claim["itemID"]])
        if not renewed.get(key, claim["epochSeconds"]) - 1e-6 <= accepted_at <= min(
            now, claim["expiresEpochSeconds"], closed.get(key, now)
        ) + 1e-6 or (key in pauses and abs(pauses[key] - accepted_at) > 1e-6):
            raise ValueError("independent-review acceptance time differs from assignment timer")
    all_events = read_jsonl(state_dir / "timer-events.jsonl")
    if (starts & closed.keys()) - pauses.keys():
        raise ValueError("closed independent-review timer lacks a durable stop")
    timer = review_timer_summary(all_events, design, now=now)
    if not set(timer["activeReviewers"]) <= active_reviewers:
        raise ValueError("independent-review timer lacks an active assignment")


def _development_first_pass_closure(private_root: Path, token: str) -> dict:
    """Close the global first-pass roster under current signed operator authority."""
    directory = development_campaign_dir(private_root)
    if not directory.is_dir():
        raise ValueError("first-pass closure requires the signed operator session")
    with state_transaction(directory):
        actor = _development_actor_session_locked(private_root, token)
        if actor is None or actor["role"] != "operator" or actor["language"] is not None:
            raise ValueError("first-pass closure requires the signed operator session")
        admission = _current_development_probability_admission_locked(private_root)
        if actor["actorID"] != admission["proposal"]["operatorID"]:
            raise ValueError("first-pass closure requires the signed operator session")
        _, frame, design, _ = _development_regeneration_inputs_locked(private_root)
        state_dir = directory / "frozen-review-state"
        with state_transaction(state_dir):
            now = time.time()
            if now >= actor["expiresAtEpoch"]:
                raise ValueError("operator authority expired")
            if _terminal_exists(state_dir):
                terminal = _read_terminal_snapshot(state_dir)
                if _terminal_evidence_hashes(state_dir) != terminal["evidenceFileSHA256"]:
                    raise ValueError("terminal review snapshot differs from recorded evidence")
                now = terminal["cutoffEpochSeconds"]
            first, journal = _guided_first_pass_evidence(frame, design, state_dir, admission, now)
            existing = _guided_first_pass_closure_record(frame, design, state_dir, admission,
                                                         first, journal, now=now,
                                                         recover=not _terminal_exists(state_dir))
            if existing is not None:
                return existing
            _require_review_collection_open(state_dir)
            if _settle_first_pass_assignments(state_dir, design, now):
                raise ValueError("first-pass roster has active assignments")
            first, journal = _guided_first_pass_evidence(frame, design, state_dir, admission, now)
            timers = read_jsonl(state_dir / "timer-events.jsonl")
            receipt = _first_pass_closure_value(design, admission, first, journal, timers, now)
            roster = receipt["firstPassRosterSeal"]
            _human_label_snapshot(frame, design, state_dir, roster, now=now)
            # Receipt commits the transition. A failed roster publication is recoverable
            # only from the identical, validated receipt; first-pass mutations stay closed.
            immutable_private_json(state_dir / "first-pass-closure.json", receipt)
            immutable_private_json(state_dir / "first-pass-roster-seal.json", roster)
            return receipt


_TERMINAL_EVIDENCE_FILES = (
    "audit-design.json", "calibration-evidence.json", "first-pass-closure.json",
    "first-pass-roster-seal.json", "first-pass-assignments.jsonl",
    "second-review-assignments.jsonl", "adjudication-assignments.jsonl",
    *_CALIBRATION_SOURCE_FILES,
)


def _terminal_evidence_hashes(state_dir: Path) -> dict:
    hashes = {}
    for name in _TERMINAL_EVIDENCE_FILES:
        path = state_dir / name
        if path.is_symlink() or (path.exists() and (
            not path.is_file() or path.stat().st_nlink != 1
            or stat.S_IMODE(path.stat().st_mode) != 0o600
        )):
            raise ValueError(f"unsafe terminal review evidence: {name}")
        hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
    return hashes


def _read_terminal_snapshot(state_dir: Path) -> dict:
    path = _terminal_path(state_dir)
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1 \
            or stat.S_IMODE(path.stat().st_mode) != 0o600:
        raise ValueError("unsafe terminal review snapshot")
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict) or value.get("artifactKind") != "developmentTerminalReviewSnapshot" \
            or value.get("terminalSnapshotSHA256") != digest({
                key: field for key, field in value.items() if key != "terminalSnapshotSHA256"
            }):
        raise ValueError("terminal review snapshot failed integrity validation")
    return value


def _terminal_snapshot_value(frame: dict, design: dict, state_dir: Path,
                             admission: dict, closure: dict, cutoff: float) -> dict:
    hashes = _terminal_evidence_hashes(state_dir)
    if type(cutoff) not in (int, float) or not math.isfinite(cutoff) \
            or cutoff < closure["cutoffEpochSeconds"]:
        raise ValueError("invalid terminal review cutoff")
    if any(_review_assignments(state_dir, phase)[1] for phase in ("first", "second", "adjudicator")):
        raise ValueError("terminal review has active assignments")
    log = _human_label_snapshot(frame, design, state_dir, closure["firstPassRosterSeal"], now=cutoff)
    if log["timerSummary"]["activeReviewers"] or log["timerSummary"]["asOfEpochSeconds"] != cutoff:
        raise ValueError("terminal review has active timers or evidence after its cutoff")
    reliability = log["reliability"]
    if not log["timerSummary"]["capReached"]:
        if reliability["missingSecondReviewItemIDs"]:
            raise ValueError("terminal review requires the remaining independent reviews below the cap")
        if reliability["missingAdjudicationItemIDs"]:
            raise ValueError("terminal review requires the remaining adjudications below the cap")
    labels = resolved_human_labels(log, design)
    if hashes != _terminal_evidence_hashes(state_dir):
        raise ValueError("terminal review evidence changed during capture")
    value = {
        "schemaVersion": 1, "artifactKind": "developmentTerminalReviewSnapshot",
        "campaignSHA256": admission["proposal"]["campaignSHA256"],
        "admissionSHA256": admission["admissionSHA256"],
        "producerBinding": admission["proposal"]["producerBinding"],
        "operatorID": admission["proposal"]["operatorID"],
        "frameSHA256": frame["frameSHA256"], "auditDesignSHA256": design["auditDesignSHA256"],
        "firstPassClosureSHA256": closure["closureSHA256"],
        "cutoffEpochSeconds": cutoff,
        "reason": "personTimeCapReached" if log["timerSummary"]["capReached"] else "requiredReviewsCompleted",
        "missingFirstReviewItemIDs": closure["unsubmittedItemIDs"],
        "missingSecondReviewItemIDs": reliability["missingSecondReviewItemIDs"],
        "missingAdjudicationItemIDs": reliability["missingAdjudicationItemIDs"],
        "unknownItemIDs": [item for item, label in labels.items()
                           if label is None or label["action"] == "cannotJudge"],
        "evidenceFileSHA256": hashes, "humanLabelLog": log,
    }
    value["terminalSnapshotSHA256"] = digest(value)
    return value


def _development_terminal_snapshot(private_root: Path, token: str) -> dict:
    """Commit one terminal review cutoff under signed operator and campaign custody."""
    directory = development_campaign_dir(private_root)
    if not directory.is_dir():
        raise ValueError("terminal review requires the signed operator session")
    with state_transaction(directory):
        actor = _development_actor_session_locked(private_root, token)
        if actor is None or actor["role"] != "operator" or actor["language"] is not None:
            raise ValueError("terminal review requires the signed operator session")
        admission = _current_development_probability_admission_locked(private_root)
        if actor["actorID"] != admission["proposal"]["operatorID"]:
            raise ValueError("terminal review requires the signed operator session")
        _, frame, design, _ = _development_regeneration_inputs_locked(private_root)
        state_dir = directory / "frozen-review-state"
        with state_transaction(state_dir):
            now = time.time()
            if now >= actor["expiresAtEpoch"]:
                raise ValueError("operator authority expired")
            _terminal_evidence_hashes(state_dir)
            existing = _read_terminal_snapshot(state_dir) if _terminal_exists(state_dir) else None
            cutoff = existing["cutoffEpochSeconds"] if existing is not None else now
            if type(cutoff) not in (int, float) or not math.isfinite(cutoff) or cutoff > now:
                raise ValueError("invalid terminal review cutoff")
            first, journal = _guided_first_pass_evidence(frame, design, state_dir, admission, cutoff)
            closure = _guided_first_pass_closure_record(frame, design, state_dir, admission,
                                                        first, journal, now=cutoff)
            if closure is None:
                raise ValueError("terminal review requires guarded first-pass closure")
            if existing is None:
                for phase in ("second", "adjudicator"):
                    if _settle_review_assignments(state_dir, design, cutoff, phase):
                        raise ValueError("terminal review has active assignments")
                _guided_later_review_evidence(frame, design, state_dir, admission, closure, cutoff)
            value = _terminal_snapshot_value(frame, design, state_dir, admission, closure, cutoff)
            if existing is not None:
                if value != existing:
                    raise ValueError("terminal review snapshot differs from recorded evidence")
                return existing
            immutable_private_json(_terminal_path(state_dir), value)
            return value


_DEVELOPMENT_ARCHIVE_NAME = "private-archive-manifest.json"
_DEVELOPMENT_SEAL_NAME = "label-output-seal.json"
_DEVELOPMENT_HUMAN_LOG_NAME = "terminal-human-log.json"
_DEVELOPMENT_REPORT_NAME = "sealed-development-report.json"
_DEVELOPMENT_COMPLETION_NAME = "completion-receipt.json"


def _validated_terminal_snapshot_locked(frame: dict, design: dict, state_dir: Path,
                                        admission: dict) -> dict:
    if not _terminal_exists(state_dir):
        raise ValueError("development archive requires a terminal review snapshot")
    snapshot = _read_terminal_snapshot(state_dir)
    cutoff = snapshot["cutoffEpochSeconds"]
    if type(cutoff) not in (int, float) or not math.isfinite(cutoff) or cutoff > time.time():
        raise ValueError("invalid terminal review cutoff")
    if _terminal_evidence_hashes(state_dir) != snapshot["evidenceFileSHA256"]:
        raise ValueError("terminal review evidence differs from recorded evidence")
    first, journal = _guided_first_pass_evidence(frame, design, state_dir, admission, cutoff)
    closure = _guided_first_pass_closure_record(frame, design, state_dir, admission,
                                                first, journal, now=cutoff)
    if closure is None or _terminal_snapshot_value(frame, design, state_dir, admission, closure, cutoff) != snapshot:
        raise ValueError("terminal review snapshot differs from recorded evidence")
    return snapshot


def _archive_member(root: Path, path: Path, *, optional: bool = False) -> tuple[str, bytes | None]:
    """Read an explicitly selected independent file, never an arbitrary directory tree."""
    path = path if path.is_absolute() else root / path
    if not path.is_relative_to(root) or ".." in path.parts \
            or any(part.casefold() == "confirmatory" for part in path.relative_to(root).parts):
        raise ValueError("archive member must stay within the private development root")
    relative = str(path.relative_to(root))
    if optional and not path.exists() and not path.is_symlink():
        return relative, None
    selected = private_file(root, path, "development archive member")
    if selected.stat().st_nlink != 1:
        raise ValueError("development archive member must be an independent regular file")
    return relative, selected.read_bytes()


def _development_archive_inputs_locked(private_root: Path, admission: dict, package: Path,
                                       frame: dict, design: dict, *, actor: dict | None = None) -> dict:
    """Capture the private in-place archive under the campaign and review-state locks.

    The caller has revalidated signed admission and regeneration before taking the
    review-state lock. An existing archive is validated against the same explicit
    member set on every seal or analysis. No actor session stores are archived.
    """
    root = private_root.resolve()
    directory = development_campaign_dir(root)
    state = directory / "frozen-review-state"
    snapshot = _validated_terminal_snapshot_locked(frame, design, state, admission)
    human_log_path = directory / _DEVELOPMENT_HUMAN_LOG_NAME
    manifest_path = directory / _DEVELOPMENT_ARCHIVE_NAME
    if actor is not None:
        if time.time() >= actor["expiresAtEpoch"]:
            raise ValueError("operator authority expired")
        immutable_private_json(human_log_path, snapshot["humanLabelLog"])

    members: dict[str, str | None] = {}

    def capture(path: Path, *, optional: bool = False, expected: str | None = None) -> bytes | None:
        name, raw = _archive_member(root, path, optional=optional)
        checksum = hashlib.sha256(raw).hexdigest() if raw is not None else None
        if expected is not None and checksum != expected:
            raise ValueError("development archive member differs from bound evidence")
        if name in members and members[name] != checksum:
            raise ValueError("development archive member changed during capture")
        members[name] = checksum
        return raw

    def record(path: Path, *, expected: str | None = None) -> dict:
        value = json.loads(capture(path, expected=expected))
        if not isinstance(value, dict):
            raise ValueError("development archive record must be an object")
        return value

    for name in ("campaign.json", "calibration-design.json", "calibration-preparation.json",
                 "calibration-authorization-verification.json", "calibration-authorization-locator.json",
                 "calibration-evidence-source.json", "calibration-freeze.json", "regeneration-selection.json",
                 "probability-admission.json"):
        capture(directory / name)
    if record(directory / "probability-admission.json") != admission:
        raise ValueError("development archive admission changed during capture")
    for name in _CALIBRATION_SOURCE_FILES:
        capture(directory / name, optional=True)
    for name, checksum in snapshot["evidenceFileSHA256"].items():
        raw = capture(state / name, optional=checksum is None, expected=checksum)
        if checksum is None and raw is not None:
            raise ValueError("unexpected terminal review evidence")
    if record(_terminal_path(state)) != snapshot or record(human_log_path) != snapshot["humanLabelLog"]:
        raise ValueError("development archive differs from terminal human evidence")

    # Original and selected producer artifacts, including every referenced bundle
    # and completed checkpoint output. The signed admission independently verifies
    # the selected inputs, outputs, model resources and producer provenance.
    selected = {}
    output_bytes = {}
    evidence_paths = admission["evidencePaths"]
    validation = admission["proposal"]["independentValidation"]
    verification = admission["verification"]
    signoff = record(Path(evidence_paths["signoffPath"]), expected=validation["signoffFileSHA256"])
    capture(Path(evidence_paths["signoffSignaturePath"]), expected=validation["signatureSHA256"])
    authorization = record(Path(evidence_paths["authorizationPath"]), expected=verification["authorizationFileSHA256"])
    capture(Path(evidence_paths["signaturePath"]), expected=verification["signatureSHA256"])
    selected_hashes = {
        "configurations": signoff["referenceConfigurationFileSHA256"],
        "reference": signoff["referenceFileSHA256"],
        "schedule": signoff["scheduledRunManifestFileSHA256"],
        "certificate": signoff["originalProducerCertificateFileSHA256"],
    }
    for producer_root in (root, package):
        inputs = {key: record(producer_root / filename, expected=selected_hashes.get(key)
                             if producer_root == package else None) for key, filename in INPUT_FILES.items()}
        bundle_hashes = {}
        for document_id, path in inputs["bundles"].items():
            raw = capture(producer_root / Path(path))
            bundle_hashes[document_id] = hashlib.sha256(raw).hexdigest()
        for row in inputs["schedule"]["runs"]:
            if row["status"] in {"validOutput", "undetermined"}:
                path = producer_root / Path(row["outputPath"])
                raw = capture(path, expected=row["outputSHA256"])
                if producer_root == package:
                    output_bytes[str(Path(row["outputPath"]))] = raw
        if producer_root == package:
            if digest(bundle_hashes) != signoff["sourceBundleBindingSHA256"]:
                raise ValueError("archive source bundle bytes differ from signed producer evidence")
            selected = inputs
    if selected["frame"] != frame or selected["design"] != design \
            or development_producer_binding(selected["certificate"],
                admission["proposal"]["producerBinding"]["sourceBundleBindingSHA256"]) != snapshot["producerBinding"]:
        raise ValueError("development archive producer differs from signed admission")

    locator = record(directory / "calibration-authorization-locator.json")
    calibration = record(Path(locator["authorizationPath"]), expected=locator["authorizationFileSHA256"])
    capture(Path(locator["signaturePath"]), expected=locator["signatureSHA256"])
    for name in ("operatorEvidence", "independentVerifierEvidence"):
        capture(Path(calibration[name + "Path"]), expected=calibration[name + "SHA256"])
    for name in ("validationEvidence", "independentVerificationEvidence"):
        capture(package / Path(signoff[name + "Path"]), expected=signoff[name + "SHA256"])
    capture(Path(authorization["staffingEvidencePath"]), expected=authorization["staffingEvidenceSHA256"])
    diagnostic_reference = record(root / "independent-diagnostic-reference.json")
    for row in diagnostic_reference["items"]:
        capture(Path(row["verificationEvidencePath"]), expected=row["verificationEvidenceSHA256"])

    archive = {
        "schemaVersion": 1, "artifactKind": "developmentPrivateArchiveManifest",
        "storage": "inPlacePrivateCampaign", "role": "development",
        "campaignSHA256": snapshot["campaignSHA256"], "admissionSHA256": snapshot["admissionSHA256"],
        "terminalSnapshotSHA256": snapshot["terminalSnapshotSHA256"],
        "producerBinding": snapshot["producerBinding"], "operatorID": snapshot["operatorID"],
        "memberFileSHA256": members,
    }
    archive["archiveSHA256"] = digest(archive)
    if actor is not None:
        if time.time() >= actor["expiresAtEpoch"]:
            raise ValueError("operator authority expired")
        immutable_private_json(manifest_path, archive)
    _, raw = _archive_member(root, manifest_path)
    if stat.S_IMODE(manifest_path.stat().st_mode) != 0o600 or json.loads(raw) != archive:
        raise ValueError("private archive manifest differs from actual campaign evidence")
    return {"archive": archive, "archiveManifestSHA256": hashlib.sha256(raw).hexdigest(),
            "terminal": snapshot, "admission": admission, "inputs": selected, "outputBytes": output_bytes,
            "configurationPath": package / INPUT_FILES["configurations"]}


def _read_published_development_seal(root: Path, directory: Path) -> dict:
    path = directory / _DEVELOPMENT_SEAL_NAME
    _, raw = _archive_member(root, path)
    if stat.S_IMODE(path.stat().st_mode) != 0o600:
        raise ValueError("published development seal is unsafe")
    return json.loads(raw)


def validated_development_archive(archive_manifest_path: Path, *, require_seal: bool = False) -> dict:
    """Revalidate canonical private campaign evidence for sealing and analysis."""
    path = archive_manifest_path.absolute()
    if path.name != _DEVELOPMENT_ARCHIVE_NAME or path.parent.name != ".development-audit-campaign" \
            or ".." in path.parts or any(part.casefold() == "confirmatory" for part in path.parts) \
            or any(part.is_symlink() for part in (path, *path.parents)) or not path.is_file():
        raise ValueError("producer-bound development requires its canonical private archive manifest")
    root = path.parent.parent
    with state_transaction(path.parent):
        admission = _current_development_probability_admission_locked(root)
        package, frame, design, _ = _development_regeneration_inputs_locked(root)
        with state_transaction(path.parent / "frozen-review-state"):
            archive = _development_archive_inputs_locked(root, admission, package, frame, design)
            if require_seal:
                archive["publishedSeal"] = _read_published_development_seal(root, path.parent)
            return archive


def _development_label_output_seal(private_root: Path, token: str) -> dict:
    """Publish an immutable archive and label/output seal for the signed operator."""
    from freeze_representative_book_experiment import _build_probability_audit_label_output_seal

    directory = development_campaign_dir(private_root)
    if not directory.is_dir():
        raise ValueError("development seal requires the signed operator session")
    with state_transaction(directory):
        actor = _development_actor_session_locked(private_root, token)
        if actor is None or actor["role"] != "operator" or actor["language"] is not None:
            raise ValueError("development seal requires the signed operator session")
        admission = _current_development_probability_admission_locked(private_root)
        if actor["actorID"] != admission["proposal"]["operatorID"]:
            raise ValueError("development seal requires the signed operator session")
        package, frame, design, _ = _development_regeneration_inputs_locked(private_root)
        with state_transaction(directory / "frozen-review-state"):
            archive = _development_archive_inputs_locked(private_root, admission, package, frame, design, actor=actor)
            inputs = archive["inputs"]
            seal = _build_probability_audit_label_output_seal(
                parent=inputs["certificate"], frame=frame, design=design, run_manifest=inputs["schedule"],
                human_log=archive["terminal"]["humanLabelLog"], reference_output=inputs["reference"],
                reference_configuration_path=archive["configurationPath"],
                archive_manifest_path=directory / _DEVELOPMENT_ARCHIVE_NAME, development_archive=archive,
            )
            if time.time() >= actor["expiresAtEpoch"]:
                raise ValueError("operator authority expired")
            seal_path = directory / _DEVELOPMENT_SEAL_NAME
            if seal_path.exists() and seal_path.stat().st_nlink != 1:
                raise ValueError("published development seal is unsafe")
            immutable_private_json(seal_path, seal)
            if seal_path.stat().st_nlink != 1:
                raise ValueError("published development seal is unsafe")
            return seal


def _development_completion_receipt(report: dict, raw: bytes) -> dict:
    receipt = {
        "schemaVersion": 1, "artifactKind": "developmentCompletionReceipt",
        "status": "reportPublished", "role": "development",
        "campaignSHA256": report["campaignSHA256"],
        "admissionSHA256": report["admissionSHA256"],
        "labelOutputSealSHA256": report["labelOutputSealSHA256"],
        "archiveManifestSHA256": report["archiveManifestSHA256"],
        "developmentReportSHA256": report["developmentReportSHA256"],
        "reportFileSHA256": hashlib.sha256(raw).hexdigest(),
        "releaseEvidenceAuthorized": False,
    }
    receipt["completionReceiptSHA256"] = digest(receipt)
    return receipt


def _development_sealed_report(private_root: Path, token: str) -> dict:
    """Reconstruct and publish private analysis; return only a completion receipt."""
    from analyze_representative_book_probability_audit import build_sealed_development_report

    root = private_root.resolve()
    directory = development_campaign_dir(root)
    if not directory.is_dir():
        raise ValueError("development report requires the signed operator session")
    with state_transaction(directory):
        actor = _development_actor_session_locked(root, token)
        if actor is None or actor["role"] != "operator" or actor["language"] is not None:
            raise ValueError("development report requires the signed operator session")
        admission = _current_development_probability_admission_locked(root)
        if actor["actorID"] != admission["proposal"]["operatorID"]:
            raise ValueError("development report requires the signed operator session")
        package, frame, design, _ = _development_regeneration_inputs_locked(root)
        with state_transaction(directory / "frozen-review-state"):
            archive = _development_archive_inputs_locked(root, admission, package, frame, design)
            archive["publishedSeal"] = _read_published_development_seal(root, directory)
            report = build_sealed_development_report(
                archive, directory / _DEVELOPMENT_ARCHIVE_NAME, Path(__file__).resolve().parents[1],
            )
            report_path = directory / _DEVELOPMENT_REPORT_NAME
            receipt_path = directory / _DEVELOPMENT_COMPLETION_NAME
            for path in (report_path, receipt_path):
                if path.is_symlink() or (path.exists() and path.stat().st_nlink != 1):
                    raise ValueError("published development report or receipt is unsafe")
            if time.time() >= actor["expiresAtEpoch"]:
                raise ValueError("operator authority expired")
            immutable_private_json(report_path, report)
            _, raw = _archive_member(root, report_path)
            receipt = _development_completion_receipt(report, raw)
            if time.time() >= actor["expiresAtEpoch"]:
                raise ValueError("operator authority expired")
            immutable_private_json(receipt_path, receipt)
            _archive_member(root, receipt_path)
            return receipt


def _development_lifecycle_locked(private_root: Path, admission: dict, *, enabled: bool,
                                  actor: dict | None = None) -> dict:
    """Project validated lifecycle state without assigning work or disclosing labels."""
    from analyze_representative_book_probability_audit import build_sealed_development_report
    from freeze_representative_book_experiment import _build_probability_audit_label_output_seal

    root = private_root.resolve()
    directory = development_campaign_dir(root)
    package, frame, design, _ = _development_regeneration_inputs_locked(root)
    state = directory / "frozen-review-state"
    with state_transaction(state):
        now = time.time()
        stage, phase = "firstReview", "first"
        if _terminal_exists(state):
            terminal = _validated_terminal_snapshot_locked(frame, design, state, admission)
            timer = terminal["humanLabelLog"]["timerSummary"]
            stage, phase = "terminalFrozen", None
            seal_path = directory / _DEVELOPMENT_SEAL_NAME
            report_path = directory / _DEVELOPMENT_REPORT_NAME
            receipt_path = directory / _DEVELOPMENT_COMPLETION_NAME
            present = lambda path: path.exists() or path.is_symlink()
            if present(seal_path):
                archive = _development_archive_inputs_locked(root, admission, package, frame, design)
                seal = _read_published_development_seal(root, directory)
                inputs = archive["inputs"]
                expected = _build_probability_audit_label_output_seal(
                    parent=inputs["certificate"], frame=frame, design=design, run_manifest=inputs["schedule"],
                    human_log=terminal["humanLabelLog"], reference_output=inputs["reference"],
                    reference_configuration_path=archive["configurationPath"],
                    archive_manifest_path=directory / _DEVELOPMENT_ARCHIVE_NAME, development_archive=archive,
                )
                if seal != expected:
                    raise ValueError("published development seal differs from archive")
                stage = "labelOutputSealed"
                if present(report_path) or present(receipt_path):
                    archive["publishedSeal"] = seal
                    report = build_sealed_development_report(
                        archive, directory / _DEVELOPMENT_ARCHIVE_NAME, Path(__file__).resolve().parents[1],
                    )
                    _, raw = _archive_member(root, report_path)
                    if stat.S_IMODE(report_path.stat().st_mode) != 0o600 or raw != (
                        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
                    ).encode("utf-8"):
                        raise ValueError("published development report differs from archive")
                    if present(receipt_path):
                        _, receipt_raw = _archive_member(root, receipt_path)
                        expected_receipt = _development_completion_receipt(report, raw)
                        if stat.S_IMODE(receipt_path.stat().st_mode) != 0o600 or receipt_raw != (
                            json.dumps(expected_receipt, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
                        ).encode("utf-8"):
                            raise ValueError("published completion receipt differs from report")
                        stage = "reportPublished"
            elif present(report_path) or present(receipt_path):
                raise ValueError("published development report lacks seal")
        else:
            first, journal = _guided_first_pass_evidence(frame, design, state, admission, now)
            closure = _guided_first_pass_closure_record(frame, design, state, admission, first, journal, now=now)
            timer = review_timer_summary(read_jsonl(state / "timer-events.jsonl"), design, now=now)
            if closure is None:
                if not _first_pass_assignments(state)[1]:
                    try:
                        _first_pass_stop_reason(design, len(first), timer)
                    except ValueError:
                        pass
                    else:
                        stage, phase = "firstPassClosureRequired", None
            else:
                roster = closure["firstPassRosterSeal"]["secondReviewItemIDs"]
                second = _phase_responses(state, "second")
                if timer["capReached"]:
                    stage, phase = "terminalFreezeRequired", None
                elif {row["itemID"] for row in second} != set(roster) or _review_assignments(state, "second")[1]:
                    stage, phase = "independentReview", "second"
                else:
                    first_by_id = {row["itemID"]: row for row in first}
                    disagreements = {row["itemID"] for row in second
                                     if human_response_key(first_by_id[row["itemID"]]) != human_response_key(row)}
                    if disagreements != {row["itemID"] for row in _phase_responses(state, "adjudicator")} \
                            or _review_assignments(state, "adjudicator")[1]:
                        stage, phase = "adjudication", "adjudicator"
                    else:
                        stage, phase = "terminalFreezeRequired", None
        result = {"stage": stage, "probabilityQueueOpen": enabled and phase is not None and not timer["capReached"],
                  "personSeconds": timer["personSeconds"], "personTimeCapSeconds": timer["personTimeCapSeconds"],
                  "capReached": timer["capReached"], "releaseEvidenceAuthorized": False}
        if actor is not None:
            role = actor["role"]
            result["probabilityQueueOpen"] &= role == phase
            result.update(role=role, language=actor["language"], expiresAtEpoch=actor["expiresAtEpoch"])
            # Reveal only progress for the currently authorized review phase.
            if role == phase:
                result["progress"] = review_progress(
                    frame, design, state, actor["actorID"],
                    queue="adjudication" if role == "adjudicator" else "probability", review_pass=role,
                )
        return result


def development_probability_status(private_root: Path, token: str, *, enabled: bool) -> dict | None:
    directory = development_campaign_dir(private_root)
    if not directory.is_dir():
        return None
    with state_transaction(directory):
        grant = _development_probability_actor_grant_locked(private_root, token)
        if grant is None:
            return None
        actor, admission = grant
        result = _development_lifecycle_locked(private_root, admission, enabled=enabled, actor=actor)
        return result if time.time() < actor["expiresAtEpoch"] else None


def development_probability_readiness(private_root: Path, actor: dict, *, enabled: bool = False) -> dict:
    """Operator-only setup status, with outcome-free workload and effort projections."""
    directory = development_campaign_dir(private_root)
    with state_transaction(directory):
        signed, _ = _verified_development_calibration_authorization(private_root)
        if actor.get("role") != "operator" or actor.get("actorID") != signed["operatorID"] \
                or actor.get("language") is not None:
            raise ValueError("probability readiness requires the authorized named operator")
        result = {"probabilityQueueOpen": False, "blockers": []}
        selection = directory / "regeneration-selection.json"
        admission_path = directory / "probability-admission.json"
        if not selection.exists() and not selection.is_symlink():
            package = directory / "regeneration"
            if not package.is_dir() or any(
                not (package / name).is_file() for name in DEVELOPMENT_REGENERATION_INPUTS
            ):
                return {**result, "stage": "regenerationRequired", "blockers": [
                    "Prepare the producer-bound regeneration package from the frozen campaign inputs."]}
            try:
                _development_regeneration_inputs_locked(private_root)
            except (ValueError, OSError, KeyError, TypeError) as error:
                return {**result, "stage": "regenerationInvalid", "blockers": [str(error)]}
            return {**result, "stage": "regenerationSelectionRequired", "blockers": [
                "Select the prepared regeneration package before any producer starts."]}
        if not admission_path.exists() and not admission_path.is_symlink():
            try:
                root, frame, _, identity = _development_regeneration_inputs_locked(private_root)
                certificate, _ = read_private(root, root / INPUT_FILES["certificate"], "certificate")
                index, _ = read_private(root, root / INPUT_FILES["bundles"], "bundle index")
                _validated_campaign_regeneration_selection(root, frame, identity, signed, certificate, index)
            except (ValueError, OSError, KeyError, TypeError) as error:
                return {**result, "stage": "regenerationInvalid", "blockers": [str(error)]}
            review_path = root / "fidelity-integrity-review-package.json"
            if not review_path.exists() and not review_path.is_symlink():
                try:
                    _, review = _development_fidelity_review_package_locked(private_root)
                except (ValueError, OSError, KeyError, TypeError) as error:
                    return {**result, "stage": "fidelityReviewPreparationBlocked", "blockers": [
                        "Complete and validate the selected producer outputs before preparing fidelity review.",
                        str(error),
                    ]}
                return {**result, "stage": "fidelityReviewRequired", "blockers": [
                    "Prepare the exact fidelity and integrity review package for the validation owner and independent verifier."
                ], "fidelityReview": {
                    "currentGaps": review["currentGaps"],
                    "requiredSignoffBindings": review["requiredSignoffBindings"],
                    "releaseEvidenceAuthorized": False,
                }}
            try:
                review = _current_development_fidelity_review_package_locked(private_root)
            except (ValueError, OSError, KeyError, TypeError) as error:
                return {**result, "stage": "fidelityReviewInvalid", "blockers": [str(error)]}
            return {**result, "stage": "probabilityAdmissionRequired", "blockers": [
                "Complete the validation-owner evidence, independent verification and signed probability admission."
            ], "fidelityReview": {
                "reviewPackagePath": str(review_path),
                "reviewPackageSHA256": review["reviewPackageSHA256"],
                "currentGaps": review["currentGaps"],
                "requiredSignoffBindings": review["requiredSignoffBindings"],
                "releaseEvidenceAuthorized": False,
            }}
        try:
            admission = _current_development_probability_admission_locked(private_root)
        except (ValueError, OSError, KeyError, TypeError) as error:
            return {**result, "stage": "probabilityAdmissionInvalid", "blockers": [str(error)]}
        feasibility = admission["proposal"]["feasibility"]
        workload = feasibility["reviewReadiness"]
        evidence = imported_calibration(directory / "frozen-review-state")
        calibration_seconds = evidence["sourceHumanLabelLog"]["timerSummary"]["personSeconds"]
        projected_seconds = (calibration_seconds + workload["adjudicationReserveSeconds"]
                             + workload["minimumProbabilityJudgmentsIncludingSecondReview"]
                             * workload["forecastSecondsPerJudgment"])
        lifecycle = _development_lifecycle_locked(private_root, admission, enabled=enabled)
        return {
            **result, **lifecycle,
            "admissionSHA256": admission["admissionSHA256"],
            "assignments": admission["verification"]["assignments"],
            "workload": workload,
            "outcomeFreePrecision": feasibility["perfectZeroResidualPreflight"],
            "calibrationPersonSeconds": calibration_seconds,
            "projectedFullWorkloadPersonSeconds": projected_seconds,
            "fullWorkloadFitsForecast": projected_seconds <= workload["maximumActivePersonSeconds"],
            "blockers": [] if enabled or lifecycle["stage"] == "reportPublished" else [
                "Complete and verify the guided probability review lifecycle before opening queues.",
                "Confirm actual participant availability before requesting probability judgments."],
        }


def freeze_development_calibration(private_root: Path, actor: dict, body: dict) -> dict:
    """Seal one source snapshot, freeze its budget and idempotently import to review state."""
    if actor["role"] != "operator" or not isinstance(body, dict) or set(body) != {
        "proposalSHA256", "forecastSecondsPerJudgment", "adjudicationReserveSeconds",
        "procedureAuthorityAttested", "correctnessIndependentAttested", "rationale",
    } or body["procedureAuthorityAttested"] is not True \
            or body["correctnessIndependentAttested"] is not True \
            or not isinstance(body["rationale"], str) \
            or not 1 <= len(body["rationale"].strip()) <= 2000:
        raise ValueError("operator must attest the signed timing procedure and budget rationale")
    forecast, reserve = body["forecastSecondsPerJudgment"], body["adjudicationReserveSeconds"]
    try:
        valid_forecast = (not isinstance(forecast, bool)
                          and isinstance(forecast, (int, float))
                          and math.isfinite(float(forecast)) and forecast > 0)
    except (OverflowError, ValueError):
        valid_forecast = False
    if not valid_forecast or isinstance(reserve, bool) or not isinstance(reserve, int) or reserve < 0:
        raise ValueError("forecast must be positive and finite; adjudication reserve must be nonnegative seconds")
    directory = development_campaign_dir(private_root)
    with state_transaction(directory):
        frame, design, source_log, proposal = _development_freeze_proposal_locked(private_root)
        if body["proposalSHA256"] != proposal["proposalSHA256"]:
            raise ValueError("calibration freeze proposal is stale; review the current observed effort")
        frozen = make_design(
            frame, seed=design["seed"], quotas=design["quotas"],
            diagnostic_ids=design["diagnosticIDs"],
            time_limit_person_seconds=design["timeLimitPersonSeconds"],
            forecast_seconds_per_judgment=forecast, adjudication_reserve_seconds=reserve,
            lambdas=design["registeredLambdas"],
        )
        if any(frozen[key] != value for key, value in design.items()
               if key not in {"reviewBudget", "auditDesignSHA256"}):
            raise ValueError("budget freeze changed the previously selected probability sample")
        observed = source_log["timerSummary"]["personSeconds"]
        if observed + 2 * forecast + reserve > design["timeLimitPersonSeconds"]:
            raise ValueError("approved forecast and reserve leave no capacity for first and second review")
        source_path = directory / "calibration-evidence-source.json"
        if source_path.is_symlink():
            raise ValueError("sealed calibration evidence is unsafe")
        if source_path.exists():
            if not source_path.is_file() or stat.S_IMODE(source_path.stat().st_mode) != 0o600:
                raise ValueError("sealed calibration evidence is unsafe")
            evidence = json.loads(source_path.read_text(encoding="utf-8"))
            sealed_log = evidence.get("sourceHumanLabelLog", {})
            if any(sealed_log.get(key) != source_log.get(key) for key in (
                "entries", "adjudications", "reviewers", "qualifications", "timerEvents",
                "firstPassRosterSeal",
            )) or evidence.get("sourceFrame") != frame or evidence.get("sourceDesign") != design:
                raise ValueError("sealed calibration source differs from current evidence")
        else:
            evidence = {
                "schemaVersion": 1, "artifactKind": "humanCalibrationEvidence",
                "sourceFrame": frame, "sourceDesign": design, "sourceHumanLabelLog": source_log,
            }
            evidence["calibrationEvidenceSHA256"] = digest(evidence)
        validate_calibration_evidence(evidence, frame, frozen)
        receipt = {
            "schemaVersion": 1, "artifactKind": "developmentCalibrationBudgetFreeze",
            "proposalSHA256": proposal["proposalSHA256"],
            "sourceJournalSHA256": proposal["sourceJournalSHA256"],
            "authorizationVerificationSHA256": proposal["authorizationVerificationSHA256"],
            "operatorID": actor["actorID"],
            "procedureAuthorityAttested": True,
            "correctnessIndependentAttested": True,
            "rationale": body["rationale"].strip(),
            "observedPersonSeconds": observed,
            "forecastSecondsPerJudgment": forecast,
            "adjudicationReserveSeconds": reserve,
            "plannedMaxJudgments": len(frozen["reviewOrder"]) + math.ceil(len(frozen["reviewOrder"]) / 5),
            "projectedFullReviewSeconds": observed + forecast * (
                len(frozen["reviewOrder"]) + math.ceil(len(frozen["reviewOrder"]) / 5)
            ) + reserve,
            "calibrationEvidenceSHA256": evidence["calibrationEvidenceSHA256"],
            "frozenAuditDesignSHA256": frozen["auditDesignSHA256"],
        }
        receipt["freezeSHA256"] = digest(receipt)
        target = directory / "frozen-review-state"
        if target.is_symlink() or (target.exists() and not target.is_dir()):
            raise ValueError("frozen review directory is unsafe")
        # Sealing the source first blocks every later guided state mutation, even if
        # the subsequent target import is interrupted. Retrying restores that import.
        immutable_private_json(source_path, evidence)
        immutable_private_json(target / "audit-design.json", frozen)
        immutable_private_json(directory / "calibration-freeze.json", receipt)
        import_calibration_evidence(frame, frozen, target, evidence)
        return {**_frozen_calibration_status_locked(
                    private_root, proposal, frame, design, source_log,
                ),
                "projectedFullReviewSeconds": receipt["projectedFullReviewSeconds"],
                "timeLimitPersonSeconds": design["timeLimitPersonSeconds"]}


def item_index(frame: dict) -> dict[str, tuple[dict, dict]]:
    result = {}
    for doc in frame["documents"]:
        for item in doc.get("occurrences", []):
            result[item["itemID"]] = (doc, item)
    return result


def blind_item(frame: dict, item_id: str) -> dict:
    doc, item = item_index(frame)[item_id]
    return {
        "itemID": item["itemID"],
        "language": doc["language"],
        "surface": item["surface"],
        "context": item["context"],
        "contextFingerprint": item["contextFingerprint"],
        "sourceUnitNumber": item["sourceUnitNumber"],
        "sampledUnitIndex": item["sampledUnitIndex"],
        "utf16Location": item["utf16Location"],
        "utf16Length": item["utf16Length"],
    }


@serialized_state_change
def register_reviewer(state_dir: Path, reviewer_id: str, languages: list[str],
                      ontology_acknowledged: bool, *, privacy_acknowledged: bool = False,
                      proficiency_language: str | None = None) -> dict:
    if not reviewer_id.strip() or not set(languages) <= {"en", "de"} or not languages:
        raise ValueError("reviewer requires an ID and declared EN/DE competence")
    if ontology_acknowledged is not True:
        raise ValueError("reviewer must acknowledge the coarse POS ontology")
    if proficiency_language is not None and proficiency_language not in languages:
        raise ValueError("reviewer proficiency declaration must match the assigned language")
    path = state_dir / "reviewers.jsonl"
    existing = {row["reviewerID"]: row for row in read_jsonl(path)}
    value = {
        "reviewerID": reviewer_id,
        "languages": sorted(set(languages)),
        "ontologyAcknowledged": True,
        "registeredAtUTC": utc_now(),
    }
    if privacy_acknowledged:
        value["privacyAcknowledged"] = True
    if proficiency_language is not None:
        value["languageProficiencyDeclared"] = True
        value["proficiencyLanguage"] = proficiency_language
    prior = existing.get(reviewer_id)
    if prior:
        if prior["languages"] != value["languages"] or prior["ontologyAcknowledged"] is not True \
                or (privacy_acknowledged and prior.get("privacyAcknowledged") is not True) \
                or (proficiency_language is not None
                    and (prior.get("languageProficiencyDeclared") is not True
                         or prior.get("proficiencyLanguage") != proficiency_language)):
            raise ValueError("reviewer registration is immutable; use a new reviewer ID for changed declarations")
        return prior
    append_jsonl(path, value)
    return value


@serialized_state_change
def record_reviewer_qualification(
    frame: dict,
    design: dict,
    state_dir: Path,
    *,
    reviewer_id: str,
    language: str,
    calibration_item_ids: list[str],
    calibration_result: str,
    calibration_reference_sha256: str,
    limitations: list[str],
    independent_verification: dict | None = None,
) -> dict:
    evidence = imported_calibration(state_dir)
    if evidence is not None and any(
        row["reviewerID"] == reviewer_id and row["language"] == language
        for row in evidence["sourceHumanLabelLog"]["qualifications"]
    ):
        raise ValueError("reviewer qualification was already recorded during calibration")
    reviewers = {row["reviewerID"]: row for row in read_jsonl(state_dir / "reviewers.jsonl")}
    reviewer = reviewers.get(reviewer_id)
    if reviewer is None or language not in reviewer.get("languages", []):
        raise ValueError("qualification requires a registered reviewer and declared language")
    if calibration_result not in {
        "passedKnownReferenceCalibration",
        "didNotPassKnownReferenceCalibration",
    }:
        raise ValueError("unsupported calibration result")
    if not isinstance(calibration_reference_sha256, str) \
            or len(calibration_reference_sha256) != 64 \
            or set(calibration_reference_sha256) - set("0123456789abcdef"):
        raise ValueError("qualification requires the private known-reference SHA-256")
    if not isinstance(limitations, list) \
            or any(not isinstance(item, str) or not item.strip() for item in limitations):
        raise ValueError("qualification limitations must be an explicit string list")
    calibration_ids = list(dict.fromkeys(calibration_item_ids))
    if not calibration_ids or len(calibration_ids) != len(calibration_item_ids) \
            or not set(calibration_ids) <= set(design.get("diagnosticIDs", [])):
        raise ValueError("qualification calibration items must be unique frozen diagnostics")
    index = item_index(frame)
    if any(index[item_id][0]["language"] != language for item_id in calibration_ids):
        raise ValueError("qualification calibration items target another language")
    diagnostic_submissions = {
        row["itemID"]: digest(row)
        for row in read_jsonl(state_dir / "submissions.jsonl")
        if row.get("queue") == "diagnostic"
        and row.get("pass") == "first"
        and row.get("reviewerID") == reviewer_id
        and row.get("frameSHA256") == frame["frameSHA256"]
        and row.get("auditDesignSHA256") == design["auditDesignSHA256"]
    }
    if not set(calibration_ids) <= set(diagnostic_submissions):
        raise ValueError("qualification requires completed diagnostic calibration responses")
    path = state_dir / "qualifications.jsonl"
    prior = [
        row for row in read_jsonl(path)
        if row.get("reviewerID") == reviewer_id and row.get("language") == language
    ]
    value = {
        "schemaVersion": 1,
        "artifactKind": "humanReviewerQualification",
        "auditDesignSHA256": design["auditDesignSHA256"],
        "frameSHA256": frame["frameSHA256"],
        "reviewerID": reviewer_id,
        "language": language,
        "calibrationItemIDs": calibration_ids,
        "calibrationSubmissionSHA256ByItemID": {
            item_id: diagnostic_submissions[item_id] for item_id in calibration_ids
        },
        "calibrationResult": calibration_result,
        "calibrationReferenceSHA256": calibration_reference_sha256,
        "status": (
            "qualified"
            if calibration_result == "passedKnownReferenceCalibration"
            else "exploratory"
        ),
        "limitations": limitations,
        "recordedAtUTC": utc_now(),
        "humanProvenance": True,
    }
    if independent_verification is not None:
        value["independentVerification"] = independent_verification
    if prior:
        previous = prior[0]
        comparable = {key: entry for key, entry in value.items() if key != "recordedAtUTC"}
        if len(prior) == 1 and all(previous.get(key) == entry for key, entry in comparable.items()):
            return previous
        raise ValueError("reviewer qualification is immutable for this reviewer/language")
    value["qualificationSHA256"] = digest(value)
    append_jsonl(path, value)
    return value


def reviewer_is_qualified(
    state_dir: Path,
    reviewer_id: str,
    language: str,
    *,
    frame_sha256: str,
    audit_design_sha256: str,
) -> bool:
    evidence = imported_calibration(state_dir)
    if evidence is not None and any(
        row["reviewerID"] == reviewer_id
        and row["language"] == language
        and row["status"] == "qualified"
        for row in evidence["sourceHumanLabelLog"]["qualifications"]
    ):
        return True
    diagnostic_submission_hashes = {
        row["itemID"]: digest(row)
        for row in read_jsonl(state_dir / "submissions.jsonl")
        if row.get("queue") == "diagnostic"
        and row.get("pass") == "first"
        and row.get("reviewerID") == reviewer_id
        and row.get("frameSHA256") == frame_sha256
        and row.get("auditDesignSHA256") == audit_design_sha256
    }
    return any(
        row.get("schemaVersion") == 1
        and row.get("artifactKind") == "humanReviewerQualification"
        and row.get("reviewerID") == reviewer_id
        and row.get("language") == language
        and row.get("frameSHA256") == frame_sha256
        and row.get("auditDesignSHA256") == audit_design_sha256
        and row.get("calibrationResult") == "passedKnownReferenceCalibration"
        and row.get("status") == "qualified"
        and row.get("humanProvenance") is True
        and isinstance(row.get("calibrationItemIDs"), list)
        and row.get("calibrationSubmissionSHA256ByItemID") == {
            item_id: diagnostic_submission_hashes.get(item_id)
            for item_id in row.get("calibrationItemIDs", [])
        }
        and all(
            diagnostic_submission_hashes.get(item_id) is not None
            for item_id in row.get("calibrationItemIDs", [])
        )
        and row.get("qualificationSHA256")
        == digest({k: v for k, v in row.items() if k != "qualificationSHA256"})
        for row in read_jsonl(state_dir / "qualifications.jsonl")
    )


def timer_summary(
    events: list[dict],
    *,
    now: float | None = None,
    session_limit_seconds: float | None = None,
    person_time_cap_seconds: float | None = None,
) -> dict:
    """Replay timer events with hard per-session and combined-person-time limits.

    Person-time is integrated over the set of simultaneously active reviewers,
    so overlapping sessions are charged independently.  A reviewer session
    expires automatically at the frozen session limit even if the client never
    sends a pause event.  Once the combined cap is reached no session remains
    active and additional wall time cannot increase the recorded budget.
    """
    current = time.time() if now is None else float(now)
    indexed = list(enumerate(events))
    indexed.sort(key=lambda pair: (float(pair[1]["epochSeconds"]), pair[0]))
    if indexed:
        current = max(current, float(indexed[-1][1]["epochSeconds"]))

    active_since: dict[str, float] = {}
    total = 0.0
    by_reviewer: dict[str, float] = {}
    cap_reached = False
    cursor = float(indexed[0][1]["epochSeconds"]) if indexed else current

    session_limit = (
        float(session_limit_seconds)
        if isinstance(session_limit_seconds, (int, float)) and session_limit_seconds > 0
        else None
    )
    person_cap = (
        float(person_time_cap_seconds)
        if isinstance(person_time_cap_seconds, (int, float)) and person_time_cap_seconds >= 0
        else None
    )

    def accrue_until(target: float) -> None:
        nonlocal cursor, total, cap_reached
        target = max(cursor, float(target))
        while cursor < target and active_since and not cap_reached:
            boundary = target
            if session_limit is not None:
                boundary = min(
                    boundary,
                    min(started + session_limit for started in active_since.values()),
                )
            delta = max(0.0, boundary - cursor)
            if delta > 0:
                if person_cap is not None:
                    remaining = max(0.0, person_cap - total)
                    if remaining <= 0:
                        cap_reached = True
                        active_since.clear()
                        cursor = boundary
                        break
                    seconds_to_cap = remaining / len(active_since)
                    if seconds_to_cap <= delta:
                        for reviewer in active_since:
                            by_reviewer[reviewer] = by_reviewer.get(reviewer, 0.0) + seconds_to_cap
                        total = person_cap
                        cursor += seconds_to_cap
                        cap_reached = True
                        active_since.clear()
                        break
                for reviewer in active_since:
                    by_reviewer[reviewer] = by_reviewer.get(reviewer, 0.0) + delta
                total += delta * len(active_since)
                cursor = boundary
            if session_limit is not None:
                expired = [
                    reviewer
                    for reviewer, started in active_since.items()
                    if started + session_limit <= cursor + 1e-12
                ]
                for reviewer in expired:
                    active_since.pop(reviewer, None)
            if delta == 0 and boundary >= target:
                break
        cursor = max(cursor, target)

    for _, event in indexed:
        timestamp = float(event["epochSeconds"])
        accrue_until(timestamp)
        if cap_reached:
            continue
        reviewer = event["reviewerID"]
        if event["action"] == "start":
            active_since.setdefault(reviewer, timestamp)
        elif event["action"] == "pause":
            active_since.pop(reviewer, None)
    accrue_until(current)

    return {
        "personSeconds": total,
        "byReviewer": by_reviewer,
        "activeReviewers": sorted(active_since),
        "sessionLimitSeconds": session_limit,
        "personTimeCapSeconds": person_cap,
        "capReached": cap_reached or (person_cap is not None and total >= person_cap),
        "asOfEpochSeconds": current,
    }


def review_timer_summary(events: list[dict], design: dict, *, now: float | None = None) -> dict:
    return timer_summary(
        events,
        now=now,
        session_limit_seconds=design.get("sessionLimitSeconds"),
        person_time_cap_seconds=design.get("timeLimitPersonSeconds"),
    )


FIRST_PASS_LEASE_SECONDS = 60


def _assignment_journal(state_dir: Path, phase: str) -> Path:
    return state_dir / {"first": "first-pass-assignments.jsonl",
                        "second": "second-review-assignments.jsonl",
                        "adjudicator": "adjudication-assignments.jsonl"}[phase]


def _phase_response_path(state_dir: Path, phase: str) -> Path:
    return state_dir / ("adjudications.jsonl" if phase == "adjudicator" else "submissions.jsonl")


def _phase_responses(state_dir: Path, phase: str) -> list[dict]:
    entries = read_jsonl(_phase_response_path(state_dir, phase))
    if phase == "adjudicator":
        return entries
    return [row for row in entries if row.get("queue") == "probability" and row.get("pass") == phase]


def _first_pass_assignments(state_dir: Path) -> tuple[dict[str, dict], dict[str, dict]]:
    return _review_assignments(state_dir, "first")


def _review_assignments(state_dir: Path, phase: str) -> tuple[dict[str, dict], dict[str, dict]]:
    """Replay durable assignment events. Return all claims and currently open claims."""
    claims: dict[str, dict] = {}
    open_claims: dict[str, dict] = {}
    for event in read_jsonl(_assignment_journal(state_dir, phase)):
        assignment_id = event["assignmentID"]
        if event["action"] == "claim":
            claims[assignment_id] = event
            open_claims[assignment_id] = dict(event)
        elif event["action"] == "renew" and assignment_id in open_claims:
            open_claims[assignment_id]["expiresEpochSeconds"] = event["expiresEpochSeconds"]
        elif event["action"] in {"release", "complete"}:
            open_claims.pop(assignment_id, None)
    return claims, open_claims


def _pause_reviewer_locked(state_dir: Path, design: dict, reviewer_id: str, now: float,
                           reason: str, *, assignment_id: str | None = None) -> None:
    # Expiry may be discovered after other reviewers have recorded later events.
    # Evaluate the session at the actual cutoff before inserting its late pause.
    events = read_jsonl(state_dir / "timer-events.jsonl")
    # Persist assignment stops even if an apparent aggregate cap has already
    # stopped replay. A subsequently recovered earlier stop can lower that total.
    if assignment_id is not None:
        assigned = [event for event in events if event.get("assignmentID") == assignment_id]
        active = any(event["action"] == "start" for event in assigned) and not any(
            event["action"] == "pause" for event in assigned)
    else:
        active = reviewer_id in timer_summary(
            [event for event in events if event["epochSeconds"] <= now], now=now,
            session_limit_seconds=design.get("sessionLimitSeconds"),
        )["activeReviewers"]
    if active:
        append_jsonl(state_dir / "timer-events.jsonl", {
            "reviewerID": reviewer_id, "action": "pause", "epochSeconds": now,
            "recordedAtUTC": utc_now(), "reason": reason,
            **({"assignmentID": assignment_id} if assignment_id is not None else {}),
        })


def _review_acceptance_epoch(submission: dict) -> float:
    try:
        accepted = datetime.fromisoformat(submission["submittedAtUTC"])
        if accepted.tzinfo is None:
            raise ValueError("missing timezone")
        return accepted.timestamp()
    except (KeyError, TypeError, ValueError, OverflowError, OSError) as error:
        raise ValueError("invalid independent-review acceptance time") from error


def _settle_first_pass_assignments(state_dir: Path, design: dict, now: float) -> dict[str, dict]:
    return _settle_review_assignments(state_dir, design, now, "first")


def _settle_review_assignments(state_dir: Path, design: dict, now: float, phase: str) -> dict[str, dict]:
    """Close abandoned leases at their cutoff, including their active timer intervals."""
    _, open_claims = _review_assignments(state_dir, phase)
    accepted = {
        (row["reviewerID"], row["itemID"], row["frameSHA256"], row["auditDesignSHA256"]): row
        for row in _phase_responses(state_dir, phase)
    }
    # Resolve elapsed lease cutoffs before using the aggregate timer to
    # decide whether any still-live assignment has reached the cap.
    for assignment_id, claim in sorted(open_claims.items(), key=lambda pair: pair[1]["expiresEpochSeconds"]):
        submission = accepted.get((claim["reviewerID"], claim["itemID"],
                                   claim["frameSHA256"], claim["auditDesignSHA256"]))
        if submission is not None:
            # Recovery from a process failure after the submission append and
            # before the assignment completion append. A durable successor
            # keeps the same session; otherwise settle the abandoned timer.
            if not any(other_id != assignment_id and other.get("predecessorAssignmentID") == assignment_id
                       for other_id, other in open_claims.items()):
                cutoff = min(now, claim["expiresEpochSeconds"])
                accepted_at = _review_acceptance_epoch(submission)
                if not claim["epochSeconds"] - 1e-6 <= accepted_at <= cutoff + 1e-6:
                    raise ValueError("independent-review acceptance time differs from assignment interval")
                cutoff = max(claim["epochSeconds"], min(cutoff, accepted_at))
                _pause_reviewer_locked(state_dir, design, claim["reviewerID"],
                                       cutoff, "assignmentCompletionRecovered",
                                       assignment_id=assignment_id if phase != "first" else None)
            append_jsonl(_assignment_journal(state_dir, phase), {
                "assignmentID": assignment_id, "action": "complete", "epochSeconds": now,
                "submissionSHA256": digest(submission), "recordedAtUTC": utc_now(),
                "reason": "acceptedSubmissionReconciled",
            })
            open_claims.pop(assignment_id)
            continue
        if claim["expiresEpochSeconds"] > now:
            continue
        _pause_reviewer_locked(state_dir, design, claim["reviewerID"],
                               claim["expiresEpochSeconds"], "assignmentLeaseExpired",
                               assignment_id=assignment_id if phase != "first" else None)
        append_jsonl(_assignment_journal(state_dir, phase), {
            "assignmentID": assignment_id, "action": "release", "epochSeconds": now,
            "reason": "expired", "recordedAtUTC": utc_now(),
        })
        open_claims.pop(assignment_id)
    timer = review_timer_summary(read_jsonl(state_dir / "timer-events.jsonl"), design, now=now)
    for assignment_id, claim in list(open_claims.items()):
        if claim["reviewerID"] in timer["activeReviewers"] and not timer["capReached"]:
            continue
        if phase != "first":
            _pause_reviewer_locked(state_dir, design, claim["reviewerID"], now, "sessionStopped",
                                   assignment_id=assignment_id)
        append_jsonl(_assignment_journal(state_dir, phase), {
            "assignmentID": assignment_id, "action": "release", "epochSeconds": now,
            "reason": "sessionStopped", "recordedAtUTC": utc_now(),
        })
        open_claims.pop(assignment_id)
    return open_claims


@serialized_state_change
def record_timer_event(state_dir: Path, design: dict, reviewer_id: str, action: str,
                       *, epoch_seconds: float | None = None, assignment_id: str | None = None) -> dict:
    now = time.time() if epoch_seconds is None else epoch_seconds
    if assignment_id is not None:
        if action != "pause":
            raise ValueError("assignment-scoped session action must be pause")
        active = _settle_first_pass_assignments(state_dir, design, now)
        claim = active.get(assignment_id)
        if claim is None or claim["reviewerID"] != reviewer_id or \
                claim["auditDesignSHA256"] != design["auditDesignSHA256"]:
            raise ValueError("first-pass assignment is stale or expired")
    return _record_timer_event_locked(state_dir, design, reviewer_id, action, now)


def _record_timer_event_locked(state_dir: Path, design: dict, reviewer_id: str, action: str,
                               now: float) -> dict:
    if action not in {"start", "pause"}:
        raise ValueError("timer action must be start or pause")
    reviewers = {row["reviewerID"] for row in read_jsonl(state_dir / "reviewers.jsonl")}
    if reviewer_id not in reviewers:
        raise ValueError("reviewer is not registered")
    open_claims = _settle_first_pass_assignments(state_dir, design, now)
    events = read_jsonl(state_dir / "timer-events.jsonl")
    before = review_timer_summary(events, design, now=now)
    active = reviewer_id in before["activeReviewers"]
    if (action == "start" and active) or (action == "pause" and not active):
        return before
    if action == "start" and before["personSeconds"] >= design["timeLimitPersonSeconds"]:
        raise ValueError("combined reviewer person-time cap has been reached")
    event = {"reviewerID": reviewer_id, "action": action, "epochSeconds": now, "recordedAtUTC": utc_now()}
    append_jsonl(state_dir / "timer-events.jsonl", event)
    if action == "pause":
        for assignment_id, claim in open_claims.items():
            if claim["reviewerID"] == reviewer_id:
                append_jsonl(state_dir / "first-pass-assignments.jsonl", {
                    "assignmentID": assignment_id, "action": "release", "epochSeconds": now,
                    "reason": "reviewerSessionChanged", "recordedAtUTC": utc_now(),
                })
    summary = review_timer_summary(events + [event], design, now=now)
    return summary


def _reserve_allows_next(design: dict, completed_unique: int, active_seconds: float,
                         *, pending_first: int = 0) -> bool:
    budget = design["reviewBudget"]
    forecast = budget.get("forecastSecondsPerJudgment")
    if budget.get("status") != "frozen" or not isinstance(forecast, (int, float)):
        return False
    after_next = completed_unique + pending_first + 1
    second_count = math.ceil(after_next / 5)
    reserve = second_count * float(forecast) + float(budget.get("adjudicationReserveSeconds") or 0)
    return active_seconds + (pending_first + 1) * float(forecast) + reserve <= design["timeLimitPersonSeconds"]


def _reserve_allows_optional_diagnostic(
    design: dict,
    completed_unique: int,
    active_seconds: float,
    *,
    pending_first: int = 0,
) -> bool:
    """Charge one optional diagnostic without spending the next probability/re-review reserve."""
    budget = design["reviewBudget"]
    forecast = budget.get("forecastSecondsPerJudgment")
    adjudication = budget.get("adjudicationReserveSeconds")
    if budget.get("status") != "frozen" \
            or not isinstance(forecast, (int, float)) \
            or not isinstance(adjudication, (int, float)):
        return False
    after_next_probability = completed_unique + pending_first + 1
    second_count = math.ceil(after_next_probability / 5)
    required_after_diagnostic = (
        (pending_first + 1) * float(forecast)
        + second_count * float(forecast)
        + float(adjudication)
    )
    return (
        active_seconds
        + float(forecast)
        + required_after_diagnostic
        <= design["timeLimitPersonSeconds"]
    )


def next_item(frame: dict, design: dict, state_dir: Path, reviewer_id: str,
              *, queue: str, review_pass: str, reserved_first: list[dict] | None = None,
              now: float | None = None) -> tuple[dict | None, str]:
    reviewers = {row["reviewerID"]: row for row in read_jsonl(state_dir / "reviewers.jsonl")}
    reviewer = reviewers.get(reviewer_id)
    if reviewer is None:
        raise ValueError("register reviewer before starting review")
    submissions = read_jsonl(state_dir / "submissions.jsonl")
    timer = review_timer_summary(read_jsonl(state_dir / "timer-events.jsonl"), design, now=now)
    if timer["personSeconds"] >= design["timeLimitPersonSeconds"]:
        return None, "Person-time cap reached; remaining outcomes stay unknown."
    if queue == "diagnostic":
        if review_pass != "first":
            raise ValueError("diagnostic review has only one human pass")
        evidence = imported_calibration(state_dir)
        inherited_reviews = {
            (row["reviewerID"], row["itemID"])
            for row in evidence["sourceHumanLabelLog"]["entries"]
            if row["queue"] == "diagnostic"
        } if evidence is not None else set()
        prior_count = sum(
            row.get("queue") == "diagnostic"
            for row in evidence["sourceHumanLabelLog"]["entries"]
        ) if evidence is not None else 0
        if design["role"] == "development" and prior_count + sum(
            row.get("queue") == "diagnostic" for row in submissions
        ) >= 50:
            return None, "Development campaign diagnostic judgment ceiling (50) reached."
        if design["reviewBudget"].get("status") == "frozen":
            first_done = len({
                row["itemID"]
                for row in submissions
                if row.get("queue", "probability") == "probability"
                and row["pass"] == "first"
            })
            pending_first = len(reserved_first) if reserved_first is not None else len(
                _first_pass_assignments(state_dir)[1]
            )
            if not _reserve_allows_optional_diagnostic(
                design, first_done, timer["personSeconds"], pending_first=pending_first,
            ):
                return None, "Diagnostic queue is closed by the frozen probability/re-review time reserve."
        candidates = design["diagnosticIDs"]
    elif queue == "probability":
        if review_pass == "first":
            if (state_dir / "first-pass-roster-seal.json").is_file():
                return None, "First-pass review is closed by the sealed roster."
            first_done = len({
                row["itemID"]
                for row in submissions
                if row.get("queue", "probability") == "probability"
                and row["pass"] == "first"
            })
            pending_first = len(reserved_first or [])
            if not _reserve_allows_next(design, first_done, timer["personSeconds"],
                                        pending_first=pending_first):
                return None, "Probability queue is closed until/following the frozen time-reserve rule."
            candidates = design["reviewOrder"]
        elif review_pass == "second":
            seal_path = state_dir / "first-pass-roster-seal.json"
            if not seal_path.is_file():
                return None, "Second review is blocked until the first-pass roster is sealed."
            seal = json.loads(seal_path.read_text(encoding="utf-8"))
            candidates = seal["secondReviewItemIDs"]
        else:
            raise ValueError("review pass must be first or second")
    else:
        raise ValueError("queue must be diagnostic or probability")
    index = item_index(frame)
    for item_id in candidates:
        if queue == "probability" and any(
            claim["itemID"] == item_id for claim in reserved_first or []
        ):
            continue
        if queue == "diagnostic":
            already_completed = any(
                row.get("queue") == "diagnostic"
                and row.get("pass") == "first"
                and row.get("itemID") == item_id
                and row.get("reviewerID") == reviewer_id
                for row in submissions
            ) or (reviewer_id, item_id) in inherited_reviews
        else:
            already_completed = any(
                row.get("queue") == "probability"
                and row.get("pass") == review_pass
                and row.get("itemID") == item_id
                for row in submissions
            )
        if already_completed:
            continue
        doc, _ = index[item_id]
        if doc["language"] not in reviewer["languages"]:
            continue
        if queue == "probability" and not reviewer_is_qualified(
            state_dir,
            reviewer_id,
            doc["language"],
            frame_sha256=frame["frameSHA256"],
            audit_design_sha256=design["auditDesignSHA256"],
        ):
            continue
        if review_pass == "second":
            first = next((
                row for row in submissions
                if row.get("queue", "probability") == "probability"
                and row["pass"] == "first"
                and row["itemID"] == item_id
            ), None)
            if first is None:
                raise ValueError("second-review roster contains an item without a first pass")
            if first["reviewerID"] == reviewer_id:
                continue
        return blind_item(frame, item_id), "Blind item ready."
    return None, "No eligible remaining item for this reviewer/queue."


def validate_submission(frame: dict, design: dict, state_dir: Path, value: dict,
                        *, assigned_item_id: str | None = None,
                        now: float | None = None) -> dict:
    reviewer_id = value.get("reviewerID")
    item_id = value.get("itemID")
    queue = value.get("queue")
    review_pass = value.get("pass")
    action = value.get("action")
    if queue not in {"diagnostic", "probability"}:
        raise ValueError("review queue must be diagnostic or probability")
    if queue == "diagnostic" and review_pass != "first":
        raise ValueError("diagnostic review has only one human pass")
    if review_pass not in {"first", "second"} or action not in {"approve", "invalid", "cannotJudge"}:
        raise ValueError("invalid review pass/action")
    index = item_index(frame)
    allowed_ids = set(design["diagnosticIDs"] if queue == "diagnostic" else design["reviewOrder"])
    if item_id not in index or item_id not in allowed_ids:
        raise ValueError("review item is outside the frozen audit design")
    reviewers = {row["reviewerID"]: row for row in read_jsonl(state_dir / "reviewers.jsonl")}
    reviewer = reviewers.get(reviewer_id)
    if reviewer is None or index[item_id][0]["language"] not in reviewer["languages"]:
        raise ValueError("reviewer is not registered/qualified for the item language")
    prior = read_jsonl(state_dir / "submissions.jsonl")
    if queue == "diagnostic":
        evidence = imported_calibration(state_dir)
        if evidence is not None and design["role"] == "development" and any(
            row["reviewerID"] == reviewer_id and row["itemID"] == item_id
            for row in evidence["sourceHumanLabelLog"]["entries"]
        ):
            raise ValueError("diagnostic judgment was already recorded during calibration")
    if any(row.get("queue", "probability") == queue and row["reviewerID"] == reviewer_id and row["pass"] == review_pass and row["itemID"] == item_id for row in prior):
        raise ValueError("review submission is immutable and already exists")
    if queue == "probability" and any(row.get("queue", "probability") == queue and row["pass"] == review_pass and row["itemID"] == item_id for row in prior):
        raise ValueError("review item already has a submission for this pass")
    if review_pass == "second":
        if queue != "probability":
            raise ValueError("second review is defined only for the probability queue")
        seal_path = state_dir / "first-pass-roster-seal.json"
        if not seal_path.is_file() or item_id not in json.loads(seal_path.read_text())["secondReviewItemIDs"]:
            raise ValueError("item is not in the sealed second-review roster")
        first = next((row for row in prior if row.get("queue", "probability") == "probability" and row["pass"] == "first" and row["itemID"] == item_id), None)
        if first is None or first["reviewerID"] == reviewer_id:
            raise ValueError("second pass requires a genuinely distinct first reviewer")
    active = review_timer_summary(read_jsonl(state_dir / "timer-events.jsonl"), design, now=now)
    if reviewer_id not in active["activeReviewers"]:
        raise ValueError("reviewer session is paused; resume it before submitting")
    if active["personSeconds"] >= design["timeLimitPersonSeconds"]:
        raise ValueError("combined reviewer person-time cap has been reached")
    if queue == "probability" and not reviewer_is_qualified(
        state_dir,
        reviewer_id,
        index[item_id][0]["language"],
        frame_sha256=frame["frameSHA256"],
        audit_design_sha256=design["auditDesignSHA256"],
    ):
        raise ValueError("probability review requires a recorded passed calibration for this language")
    if assigned_item_id is not None:
        if queue != "probability" or item_id != assigned_item_id \
                or (review_pass == "first" and (state_dir / "first-pass-roster-seal.json").exists()):
            raise ValueError("submission is stale or outside its assigned review item")
    else:
        expected, _ = next_item(
            frame, design, state_dir, reviewer_id, queue=queue, review_pass=review_pass,
            now=now,
        )
        if expected is None or expected["itemID"] != item_id:
            raise ValueError("submission is stale or is not the next frozen review item")
    lemma = str(value.get("lemma") or "").strip()
    pos = str(value.get("pos") or "").strip()
    reason = str(value.get("reason") or "").strip()
    if action == "approve" and (not lemma or pos not in VALID_POS):
        raise ValueError("approve requires a nonempty lemma and allowed coarse POS")
    if action in {"invalid", "cannotJudge"} and not reason:
        raise ValueError("invalid/cannot-judge submissions require a reason")
    return {
        "schemaVersion": 1,
        "artifactKind": "humanAuditSubmission",
        "auditDesignSHA256": design["auditDesignSHA256"],
        "frameSHA256": frame["frameSHA256"],
        "reviewerID": reviewer_id,
        "queue": queue,
        "pass": review_pass,
        "itemID": item_id,
        "action": action,
        "lemma": lemma if action == "approve" else None,
        "pos": pos if action == "approve" else None,
        "reason": reason or None,
        "submittedAtUTC": utc_now(),
        "humanProvenance": True,
    }


def _same_response(previous: dict, value: dict) -> bool:
    action = value.get("action")
    return (
        previous.get("action") == action
        and previous.get("lemma") == (str(value.get("lemma") or "").strip() if action == "approve" else None)
        and previous.get("pos") == (str(value.get("pos") or "").strip() if action == "approve" else None)
        and previous.get("reason") == (str(value.get("reason") or "").strip() or None)
    )


@serialized_state_change
def save_submission(frame: dict, design: dict, state_dir: Path, value: dict) -> dict:
    prior = next((
        row for row in read_jsonl(state_dir / "submissions.jsonl")
        if row.get("reviewerID") == value.get("reviewerID")
        and row.get("queue") == value.get("queue")
        and row.get("pass") == value.get("pass")
        and row.get("itemID") == value.get("itemID")
        and row.get("frameSHA256") == frame["frameSHA256"]
        and row.get("auditDesignSHA256") == design["auditDesignSHA256"]
    ), None)
    if prior:
        if not _same_response(prior, value):
            raise ValueError("review submission is immutable and already exists")
        return {"accepted": True, "submissionSHA256": digest(prior), "replayed": True}
    open_claims = _settle_first_pass_assignments(state_dir, design, time.time())
    if value.get("queue") == "probability" and value.get("pass") == "first":
        if open_claims:
            raise ValueError("first-pass submissions require the assignment path while assignments are active")
    result = validate_submission(frame, design, state_dir, value)
    append_jsonl(state_dir / "submissions.jsonl", result)
    return {"accepted": True, "submissionSHA256": digest(result), "replayed": False}


@serialized_state_change
def claim_first_pass_item(frame: dict, design: dict, state_dir: Path, reviewer_id: str,
                          *, epoch_seconds: float | None = None, resume: bool = False,
                          authority_deadline: float | None = None) -> dict:
    """Exclusively assign one first-pass item within the frozen budget."""
    now = time.time() if epoch_seconds is None else float(epoch_seconds)
    active = _settle_first_pass_assignments(state_dir, design, now)
    return _claim_review_item_locked(frame, design, state_dir, reviewer_id, now, active,
                                         resume=resume, authority_deadline=authority_deadline)


def _claim_review_item_locked(frame: dict, design: dict, state_dir: Path,
                                 reviewer_id: str, now: float, active: dict[str, dict],
                                 *, predecessor_id: str | None = None, resume: bool = False,
                                 authority_deadline: float | None = None, phase: str = "first") -> dict:
    if authority_deadline is not None and now >= authority_deadline:
        raise ValueError("review authority expired")
    timer_events = read_jsonl(state_dir / "timer-events.jsonl")
    timer = review_timer_summary(timer_events, design, now=now)
    starting = reviewer_id not in timer["activeReviewers"]
    if starting and not resume:
        raise ValueError("reviewer session is paused or expired; resume before claiming")
    queue = "adjudication" if phase == "adjudicator" else "probability"
    progress = review_progress(frame, design, state_dir, reviewer_id, queue=queue, review_pass=phase)
    for claim in active.values():
        if claim["reviewerID"] != reviewer_id:
            continue
        if claim["frameSHA256"] != frame["frameSHA256"] or \
                claim["auditDesignSHA256"] != design["auditDesignSHA256"]:
            raise ValueError("active assignment belongs to a different frozen design")
        expires = claim["expiresEpochSeconds"]
        if authority_deadline is not None and authority_deadline < expires:
            expires = authority_deadline
            append_jsonl(_assignment_journal(state_dir, phase), {
                "action": "renew", "assignmentID": claim["assignmentID"], "epochSeconds": now,
                "expiresEpochSeconds": expires, "recordedAtUTC": utc_now(),
            })
        return {
            "item": blind_item(frame, claim["itemID"]), "assignmentID": claim["assignmentID"],
            "expiresEpochSeconds": expires, "statusMessage": "Assigned review item resumed.",
            "allowedPOS": sorted(VALID_POS), "progress": progress,
            **(_adjudication_answers(state_dir, claim["itemID"]) if phase == "adjudicator" else {}),
        }
    answers = {}
    if phase == "adjudicator":
        item, first, second, message = next_adjudication_item(
            frame, design, state_dir, reviewer_id, now=now,
            excluded_ids={claim["itemID"] for claim in active.values()}, guided=True,
        )
        if item is not None:
            answers = {"firstAnswer": first, "secondAnswer": second}
    else:
        item, message = next_item(
            frame, design, state_dir, reviewer_id, queue="probability", review_pass=phase,
            reserved_first=list(active.values()), now=now,
        )
    if item is None:
        _pause_reviewer_locked(state_dir, design, reviewer_id, now, "noEligibleAssignment")
        return {"item": None, "assignmentID": None, "statusMessage": message,
                "progress": progress}
    session_start = now if starting else max(
        event["epochSeconds"] for event in timer_events
        if event["reviewerID"] == reviewer_id and event["action"] == "start"
    )
    expires = min(now + FIRST_PASS_LEASE_SECONDS, session_start + design["sessionLimitSeconds"])
    if authority_deadline is not None:
        expires = min(expires, authority_deadline)
    claim = {
        "action": "claim", "assignmentID": secrets.token_hex(16),
        "frameSHA256": frame["frameSHA256"], "auditDesignSHA256": design["auditDesignSHA256"],
        "reviewerID": reviewer_id, "itemID": item["itemID"],
        "epochSeconds": now, "expiresEpochSeconds": expires, "recordedAtUTC": utc_now(),
    }
    if predecessor_id is not None:
        claim["predecessorAssignmentID"] = predecessor_id
    append_jsonl(_assignment_journal(state_dir, phase), claim)
    # Persist the lease before opening a new timer. If the process stops
    # between these writes, settlement releases the unstarted assignment.
    if starting:
        append_jsonl(state_dir / "timer-events.jsonl", {
            "reviewerID": reviewer_id, "action": "start", "epochSeconds": now, "recordedAtUTC": utc_now(),
            **({"assignmentID": claim["assignmentID"]} if phase != "first" else {}),
        })
    return {
        "item": item, "assignmentID": claim["assignmentID"],
        "expiresEpochSeconds": expires, "statusMessage": message,
        "allowedPOS": sorted(VALID_POS),
        "progress": progress, **answers,
    }


@serialized_state_change
def renew_first_pass_assignment(state_dir: Path, design: dict, reviewer_id: str,
                                assignment_id: str, *, epoch_seconds: float | None = None,
                                authority_deadline: float | None = None) -> dict:
    now = time.time() if epoch_seconds is None else float(epoch_seconds)
    return _renew_review_assignment_locked(state_dir, design, reviewer_id, assignment_id, now,
                                           authority_deadline=authority_deadline, phase="first")


def _renew_review_assignment_locked(state_dir: Path, design: dict, reviewer_id: str,
                                    assignment_id: str, now: float, *,
                                    authority_deadline: float | None, phase: str) -> dict:
    if authority_deadline is not None and now >= authority_deadline:
        raise ValueError("review authority expired")
    active = _settle_review_assignments(state_dir, design, now, phase)
    claim = active.get(assignment_id)
    if claim is None or claim["reviewerID"] != reviewer_id or \
            claim["auditDesignSHA256"] != design["auditDesignSHA256"]:
        raise ValueError(f"{phase}-pass assignment is stale or expired")
    events = read_jsonl(state_dir / "timer-events.jsonl")
    session_start = max(event["epochSeconds"] for event in events
                        if event["reviewerID"] == reviewer_id and event["action"] == "start")
    expires = min(now + FIRST_PASS_LEASE_SECONDS, session_start + design["sessionLimitSeconds"])
    if authority_deadline is not None:
        expires = min(expires, authority_deadline)
    else:
        expires = max(expires, claim["expiresEpochSeconds"])
    if expires != claim["expiresEpochSeconds"]:
        append_jsonl(_assignment_journal(state_dir, phase), {
            "action": "renew", "assignmentID": assignment_id, "epochSeconds": now,
            "expiresEpochSeconds": expires, "recordedAtUTC": utc_now(),
        })
    return {"assignmentID": assignment_id, "expiresEpochSeconds": expires}


@serialized_state_change
def submit_first_pass_assignment(frame: dict, design: dict, state_dir: Path, value: dict,
                                 assignment_id: str, *, epoch_seconds: float | None = None,
                                 advance: bool = False) -> dict:
    now = time.time() if epoch_seconds is None else float(epoch_seconds)
    return _submit_review_assignment_locked(frame, design, state_dir, value, assignment_id, now,
                                            advance=advance, phase="first")


def _submit_review_assignment_locked(frame: dict, design: dict, state_dir: Path, value: dict,
                                     assignment_id: str, now: float, *,
                                     advance: bool = False, phase: str) -> dict:
    """Accept only the holder of a live assignment, retaining exact retry acknowledgments."""
    active = _settle_review_assignments(state_dir, design, now, phase)
    claims, _ = _review_assignments(state_dir, phase)
    claim = claims.get(assignment_id)
    if claim is None or claim["frameSHA256"] != frame["frameSHA256"] or \
            claim["auditDesignSHA256"] != design["auditDesignSHA256"] or \
            claim["reviewerID"] != value.get("reviewerID") or claim["itemID"] != value.get("itemID") or \
            value.get("queue") != "probability" or value.get("pass") != phase:
        raise ValueError(f"{phase}-pass submission has no matching assignment")
    digest_field = "adjudicationSHA256" if phase == "adjudicator" else "submissionSHA256"
    prior = next((row for row in _phase_responses(state_dir, phase)
                  if row["reviewerID"] == claim["reviewerID"] and row["itemID"] == claim["itemID"]
                  and row["frameSHA256"] == frame["frameSHA256"]
                  and row["auditDesignSHA256"] == design["auditDesignSHA256"]), None)
    if prior is not None:
        if not any(event["action"] == "complete" and event["assignmentID"] == assignment_id
                   and event.get("submissionSHA256") == digest(prior)
                   for event in read_jsonl(_assignment_journal(state_dir, phase))):
            raise ValueError(f"{phase}-pass assignment is stale or expired")
        if not _same_response(prior, value):
            raise ValueError("review submission is immutable and already exists")
        acknowledgment = {"accepted": True, digest_field: digest(prior), "replayed": True}
        if advance and any(row.get("predecessorAssignmentID") == assignment_id for row in active.values()):
            acknowledgment["next"] = _claim_review_item_locked(
                frame, design, state_dir, claim["reviewerID"], now, active,
            )
        return acknowledgment
    if assignment_id not in active:
        raise ValueError(f"{phase}-pass assignment is stale or expired")
    validator = validate_adjudication if phase == "adjudicator" else validate_submission
    result = validator(frame, design, state_dir, value, assigned_item_id=claim["itemID"], now=now)
    # Preserve the acceptance instant with the response so interrupting
    # publication of its pause cannot charge the recovery delay.
    result["submittedAtUTC"] = datetime.fromtimestamp(now, timezone.utc).isoformat()
    append_jsonl(_phase_response_path(state_dir, phase), result)
    acknowledgment = {"accepted": True, digest_field: digest(result), "replayed": False}
    # Keep the old lease recoverable until its successor or a timer pause
    # has been persisted. This bounds time even after a mid-handoff crash.
    if advance:
        active.pop(assignment_id)
        acknowledgment["next"] = _claim_review_item_locked(
            frame, design, state_dir, claim["reviewerID"], now, active, predecessor_id=assignment_id,
        )
    else:
        _pause_reviewer_locked(state_dir, design, claim["reviewerID"], now, "firstPassSubmitted" if phase == "first" else "reviewSubmitted",
                               assignment_id=assignment_id if phase != "first" else None)
    append_jsonl(_assignment_journal(state_dir, phase), {
        "action": "complete", "assignmentID": assignment_id, "epochSeconds": now,
        "submissionSHA256": digest(result), "recordedAtUTC": utc_now(),
    })
    return acknowledgment


def _answer_projection(entry: dict) -> dict:
    return {
        "action": entry["action"],
        "lemma": entry.get("lemma"),
        "pos": entry.get("pos"),
        "reason": entry.get("reason"),
    }


def _adjudication_answers(state_dir: Path, item_id: str) -> dict:
    return {
        field: _answer_projection(next(row for row in _phase_responses(state_dir, phase)
                                       if row["itemID"] == item_id))
        for field, phase in (("firstAnswer", "first"), ("secondAnswer", "second"))
    }


def next_adjudication_item(
    frame: dict,
    design: dict,
    state_dir: Path,
    reviewer_id: str,
    *, now: float | None = None, excluded_ids: set[str] | None = None,
    guided: bool = False, assigned_item_id: str | None = None,
) -> tuple[dict | None, dict | None, dict | None, str]:
    reviewers = {row["reviewerID"]: row for row in read_jsonl(state_dir / "reviewers.jsonl")}
    reviewer = reviewers.get(reviewer_id)
    if reviewer is None:
        raise ValueError("register reviewer before starting adjudication")
    if not any(
        reviewer_is_qualified(
            state_dir,
            reviewer_id,
            language,
            frame_sha256=frame["frameSHA256"],
            audit_design_sha256=design["auditDesignSHA256"],
        )
        for language in reviewer.get("languages", [])
    ):
        return None, None, None, "Adjudication requires a recorded passed calibration."
    timer = review_timer_summary(read_jsonl(state_dir / "timer-events.jsonl"), design, now=now)
    if timer["personSeconds"] >= design["timeLimitPersonSeconds"]:
        return None, None, None, "Person-time cap reached; unresolved disagreements stay unknown."
    seal_path = state_dir / "first-pass-roster-seal.json"
    if not seal_path.is_file():
        return None, None, None, "Adjudication is blocked until the first-pass roster is sealed."
    roster = json.loads(seal_path.read_text(encoding="utf-8"))
    submissions = read_jsonl(state_dir / "submissions.jsonl")
    adjudicated = {row["itemID"] for row in read_jsonl(state_dir / "adjudications.jsonl")}
    first = {
        row["itemID"]: row
        for row in submissions
        if row.get("queue") == "probability" and row.get("pass") == "first"
    }
    second = {
        row["itemID"]: row
        for row in submissions
        if row.get("queue") == "probability" and row.get("pass") == "second"
    }
    index = item_index(frame)
    for item_id in roster.get("secondReviewItemIDs", []):
        if item_id in adjudicated or item_id not in first or item_id not in second:
            continue
        if item_id in (excluded_ids or set()) or (assigned_item_id is not None and item_id != assigned_item_id):
            continue
        if guided and reviewer_id in {first[item_id]["reviewerID"], second[item_id]["reviewerID"]}:
            continue
        if human_response_key(first[item_id]) == human_response_key(second[item_id]):
            continue
        doc, _ = index[item_id]
        if doc["language"] not in reviewer["languages"]:
            continue
        if not reviewer_is_qualified(
            state_dir,
            reviewer_id,
            doc["language"],
            frame_sha256=frame["frameSHA256"],
            audit_design_sha256=design["auditDesignSHA256"],
        ):
            continue
        return (
            blind_item(frame, item_id),
            _answer_projection(first[item_id]),
            _answer_projection(second[item_id]),
            "Independent disagreement ready for reasoned adjudication.",
        )
    return None, None, None, "No eligible unresolved disagreement for this reviewer."


def review_progress(frame: dict, design: dict, state_dir: Path, reviewer_id: str,
                    *, queue: str, review_pass: str) -> dict:
    """Report recorded work in the selected reviewer-visible queue."""
    reviewer = next((row for row in read_jsonl(state_dir / "reviewers.jsonl")
                     if row["reviewerID"] == reviewer_id), None)
    if reviewer is None:
        raise ValueError("register reviewer before starting review")
    index = item_index(frame)
    submissions = read_jsonl(state_dir / "submissions.jsonl")
    qualified = {
        language for language in reviewer["languages"]
        if reviewer_is_qualified(
            state_dir, reviewer_id, language,
            frame_sha256=frame["frameSHA256"],
            audit_design_sha256=design["auditDesignSHA256"],
        )
    }
    roster_path = state_dir / "first-pass-roster-seal.json"
    roster = json.loads(roster_path.read_text(encoding="utf-8")) if roster_path.is_file() else None
    if queue == "diagnostic":
        candidates = [item_id for item_id in design["diagnosticIDs"]
                      if index[item_id][0]["language"] in reviewer["languages"]]
        completed = {row["itemID"] for row in submissions
                     if row.get("queue") == "diagnostic" and row["reviewerID"] == reviewer_id}
        evidence = imported_calibration(state_dir)
        if evidence is not None:
            completed.update(row["itemID"] for row in evidence["sourceHumanLabelLog"]["entries"]
                             if row["queue"] == "diagnostic" and row["reviewerID"] == reviewer_id)
    elif queue == "probability":
        if review_pass == "second":
            first_reviewers = {row["itemID"]: row["reviewerID"] for row in submissions
                               if row.get("queue") == "probability" and row["pass"] == "first"}
            candidates = [item_id for item_id in roster["secondReviewItemIDs"]
                          if index[item_id][0]["language"] in qualified
                          and first_reviewers.get(item_id) != reviewer_id] if roster else []
        else:
            candidates = [item_id for item_id in design["reviewOrder"]
                          if index[item_id][0]["language"] in qualified]
        completed = {row["itemID"] for row in submissions
                     if row.get("queue") == "probability" and row["pass"] == review_pass}
    elif queue == "adjudication":
        first = {row["itemID"]: row for row in submissions
                 if row.get("queue") == "probability" and row["pass"] == "first"}
        second = {row["itemID"]: row for row in submissions
                  if row.get("queue") == "probability" and row["pass"] == "second"}
        candidates = [item_id for item_id in roster["secondReviewItemIDs"]
                      if item_id in first and item_id in second
                      and index[item_id][0]["language"] in qualified
                      and human_response_key(first[item_id]) != human_response_key(second[item_id])] if roster else []
        completed = {row["itemID"] for row in read_jsonl(state_dir / "adjudications.jsonl")}
    else:
        raise ValueError("unknown review queue")
    done = len(set(candidates) & completed)
    total = len(candidates)
    return {"completed": done, "total": total, "remaining": total - done}


def validate_adjudication(frame: dict, design: dict, state_dir: Path, value: dict, *,
                          assigned_item_id: str | None = None, now: float | None = None) -> dict:
    reviewer_id = value.get("reviewerID")
    item_id = value.get("itemID")
    action = value.get("action")
    index = item_index(frame)
    reviewers = {row["reviewerID"]: row for row in read_jsonl(state_dir / "reviewers.jsonl")}
    reviewer = reviewers.get(reviewer_id)
    if reviewer is None or item_id not in index \
            or index[item_id][0]["language"] not in reviewer.get("languages", []):
        raise ValueError("adjudicator is not registered/qualified for the item language")
    active = review_timer_summary(read_jsonl(state_dir / "timer-events.jsonl"), design, now=now)
    if reviewer_id not in active["activeReviewers"]:
        raise ValueError("reviewer session is paused; resume it before adjudicating")
    if active["personSeconds"] >= design["timeLimitPersonSeconds"]:
        raise ValueError("combined reviewer person-time cap has been reached")
    expected, _, _, _ = next_adjudication_item(
        frame, design, state_dir, reviewer_id, now=now, guided=assigned_item_id is not None,
        assigned_item_id=assigned_item_id,
    )
    if expected is None or expected["itemID"] != item_id:
        raise ValueError("adjudication is stale or is not the next unresolved disagreement")
    prior_adjudications = read_jsonl(state_dir / "adjudications.jsonl")
    if any(row.get("itemID") == item_id for row in prior_adjudications):
        raise ValueError("adjudication is immutable and already exists")
    submissions = read_jsonl(state_dir / "submissions.jsonl")
    first = next(
        row for row in submissions
        if row.get("queue") == "probability" and row.get("pass") == "first" and row["itemID"] == item_id
    )
    second = next(
        row for row in submissions
        if row.get("queue") == "probability" and row.get("pass") == "second" and row["itemID"] == item_id
    )
    lemma = str(value.get("lemma") or "").strip()
    pos = str(value.get("pos") or "").strip()
    reason = str(value.get("reason") or "").strip()
    if action == "approve" and (not lemma or pos not in VALID_POS):
        raise ValueError("approved adjudication requires a nonempty lemma and allowed coarse POS")
    if action not in {"approve", "invalid", "cannotJudge"}:
        raise ValueError("invalid adjudication action")
    if not reason:
        raise ValueError("adjudication requires a reason")
    return {
        "schemaVersion": 1,
        "artifactKind": "humanAuditAdjudication",
        "auditDesignSHA256": design["auditDesignSHA256"],
        "frameSHA256": frame["frameSHA256"],
        "reviewerID": reviewer_id,
        "itemID": item_id,
        "action": action,
        "lemma": lemma if action == "approve" else None,
        "pos": pos if action == "approve" else None,
        "reason": reason,
        "firstSubmissionSHA256": digest(first),
        "secondSubmissionSHA256": digest(second),
        "submittedAtUTC": utc_now(),
        "humanProvenance": True,
    }


@serialized_state_change
def save_adjudication(frame: dict, design: dict, state_dir: Path, value: dict) -> dict:
    prior = next((
        row for row in read_jsonl(state_dir / "adjudications.jsonl")
        if row.get("itemID") == value.get("itemID")
        and row.get("reviewerID") == value.get("reviewerID")
        and row.get("frameSHA256") == frame["frameSHA256"]
        and row.get("auditDesignSHA256") == design["auditDesignSHA256"]
    ), None)
    if prior:
        if not _same_response(prior, value):
            raise ValueError("adjudication is immutable and already exists")
        return {"accepted": True, "adjudicationSHA256": digest(prior), "replayed": True}
    result = validate_adjudication(frame, design, state_dir, value)
    append_jsonl(state_dir / "adjudications.jsonl", result)
    return {"accepted": True, "adjudicationSHA256": digest(result), "replayed": False}


@serialized_state_change
def seal_first_pass(design: dict, state_dir: Path) -> dict:
    if _settle_first_pass_assignments(state_dir, design, time.time()):
        raise ValueError("first-pass roster has active assignments")
    submissions = read_jsonl(state_dir / "submissions.jsonl")
    ids = sorted({
        row["itemID"]
        for row in submissions
        if row.get("queue", "probability") == "probability"
        and row["pass"] == "first"
        and row["itemID"] in design["reviewOrder"]
    })
    seal = first_pass_roster_seal(design, ids)
    path = state_dir / "first-pass-roster-seal.json"
    if path.exists():
        existing = json.loads(path.read_text(encoding="utf-8"))
        if existing != seal:
            raise ValueError("first-pass roster is already sealed with different contents")
        return existing
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=state_dir, delete=False) as output:
            temp_path = Path(output.name)
            output.write(json.dumps(seal, indent=2, sort_keys=True) + "\n")
            output.flush()
            os.fsync(output.fileno())
        os.replace(temp_path, path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    return seal


def export_human_label_log_unlocked(frame: dict, design: dict, state_dir: Path) -> dict:
    terminal = None
    if _terminal_exists(state_dir):
        terminal = _read_terminal_snapshot(state_dir)
        if _terminal_evidence_hashes(state_dir) != terminal["evidenceFileSHA256"]:
            raise ValueError("terminal review snapshot differs from recorded evidence")
    roster_path = state_dir / "first-pass-roster-seal.json"
    roster = json.loads(roster_path.read_text(encoding="utf-8")) if roster_path.is_file() else None
    if terminal is not None:
        log = _human_label_snapshot(frame, design, state_dir, roster, now=terminal["cutoffEpochSeconds"])
        if log != terminal["humanLabelLog"]:
            raise ValueError("terminal human-label snapshot differs from recorded evidence")
        return log
    return _human_label_snapshot(frame, design, state_dir, roster)


def _human_label_snapshot(frame: dict, design: dict, state_dir: Path, roster: dict | None,
                          *, now: float | None = None) -> dict:
    timer_events = read_jsonl(state_dir / "timer-events.jsonl")
    value = {
        "schemaVersion": 1,
        "evidenceRoute": "probabilityAudit",
        "artifactKind": "humanLabelLog",
        "frameSHA256": frame["frameSHA256"],
        "auditDesignSHA256": design["auditDesignSHA256"],
        "entries": read_jsonl(state_dir / "submissions.jsonl"),
        "adjudications": read_jsonl(state_dir / "adjudications.jsonl"),
        "reviewers": read_jsonl(state_dir / "reviewers.jsonl"),
        "qualifications": read_jsonl(state_dir / "qualifications.jsonl"),
        "timerEvents": timer_events,
        "timerSummary": review_timer_summary(timer_events, design, now=now),
        "firstPassRosterSeal": roster,
    }
    evidence = imported_calibration(state_dir)
    if evidence is not None:
        validate_calibration_evidence(evidence, frame, design)
        value["calibrationEvidence"] = evidence
    value["reliability"] = human_reliability_summary(value)
    value["humanLabelLogSHA256"] = digest(value)
    validate_human_label_log(value, frame, design)
    return value


@serialized_state_change(allow_terminal=True)
def export_human_label_log(frame: dict, design: dict, state_dir: Path, output: Path) -> dict:
    value = export_human_label_log_unlocked(frame, design, state_dir)
    if _terminal_exists(state_dir):
        if output.resolve().is_relative_to(state_dir.resolve()):
            raise ValueError("terminal export must be outside frozen review state")
        immutable_private_json(output, value)
    else:
        atomic_private_json(output, value)
    return value


class ReviewHandler(BaseHTTPRequestHandler):
    frame: dict
    design: dict
    state_dir: Path
    development_private_root: Path | None = None
    development_campaign_enabled = False
    development_probability_enabled = False
    development_action_token = ""

    def _json(self, status: int, value: dict) -> None:
        payload = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        return json.loads(self.rfile.read(length) or b"{}")

    def _development_request_token(self, *, action: bool = False) -> str | None:
        origin = self.headers.get("Origin")
        if (origin and origin != f"http://{self.headers.get('Host')}") \
                or self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
            return None
        if action and self.headers.get("X-Development-Action") != self.development_action_token:
            return None
        auth = self.headers.get("Authorization", "")
        return auth.removeprefix("Bearer ") if auth.startswith("Bearer ") else ""

    def _development_action_allowed(self) -> bool:
        if self._development_request_token(action=True) is None:
            return False
        receipt_path = development_campaign_dir(self.development_private_root) / "calibration-authorization-verification.json"
        if not receipt_path.exists() and not receipt_path.is_symlink():
            return True
        actor = self._development_actor()
        return actor is not None and actor["role"] == "operator"

    def _development_actor(self, *, probability: bool = False) -> dict | None:
        token = self._development_request_token()
        if not token:
            return None
        authenticate = development_probability_actor_session if probability else development_actor_session
        return authenticate(self.development_private_root, token)

    def _development_probability_post(self) -> None:
        token = self._development_request_token(action=True)
        if not token:
            self._json(403, {"error": "A same-origin signed development action is required."})
            return
        operation = self.path.removeprefix("/api/development-probability/")
        if operation in {"claim", "renew", "pause", "submit"}:
            self._json(200, _development_review_mutation(
                self.development_private_root, token, operation, self._body(),
            ))
            return
        operations = {
            "close-first-pass": (_development_first_pass_closure, "firstPassClosed"),
            "freeze-terminal": (_development_terminal_snapshot, "terminalFrozen"),
            "seal": (_development_label_output_seal, "labelOutputSealed"),
            "report": (_development_sealed_report, "reportPublished"),
        }
        if operation not in operations:
            self._json(403, {"error": "Unknown guided probability action."})
            return
        if self._body() != {}:
            raise ValueError("operator actions use canonical campaign evidence")
        action, stage = operations[operation]
        action(self.development_private_root, token)
        self._json(200, {"stage": stage, "releaseEvidenceAuthorized": False})

    def do_GET(self) -> None:  # noqa: N802
        try:
            parsed = urlparse(self.path)
            if self.development_private_root is not None:
                if parsed.path == "/":
                    html = DEVELOPMENT_PREFLIGHT_HTML.replace(
                        "__CAMPAIGN_ENABLED__", "true" if self.development_campaign_enabled else "false"
                    ).replace("__ACTION_TOKEN__", self.development_action_token)
                    payload = html.encode("utf-8")
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                    return
                if parsed.path == "/api/development-preflight":
                    self._json(200, development_preflight(self.development_private_root))
                    return
                if parsed.path == "/api/development-campaign" and self.development_campaign_enabled:
                    status = development_campaign_status(self.development_private_root)
                    receipt = development_campaign_dir(self.development_private_root) / "calibration-authorization-verification.json"
                    self._json(200, {"started": status["started"], "stage": status["stage"],
                                     "actorSessionRequired": receipt.exists() or receipt.is_symlink()})
                    return
                if parsed.path == "/api/development-session" and self.development_campaign_enabled:
                    actor = self._development_actor()
                    self._json(200 if actor else 401, actor or {"error": "actor session expired or unavailable"})
                    return
                if parsed.path == "/api/development-probability/session" and self.development_campaign_enabled:
                    actor = self._development_actor(probability=True)
                    self._json(200 if actor else 401, actor or {"error": "probability actor session expired or unavailable"})
                    return
                if parsed.path == "/api/development-probability/status" and self.development_campaign_enabled:
                    token = self._development_request_token()
                    result = development_probability_status(
                        self.development_private_root, token, enabled=self.development_probability_enabled,
                    ) if token else None
                    self._json(200 if result is not None else 401, result or {"error": "probability actor session expired or unavailable"})
                    return
                if parsed.path == "/api/development-probability/readiness" and self.development_campaign_enabled:
                    actor = self._development_actor()
                    if actor is None:
                        self._json(401, {"error": "actor session expired or unavailable"})
                    elif actor["role"] != "operator":
                        self._json(403, {"error": "probability readiness requires an operator"})
                    else:
                        self._json(200, development_probability_readiness(
                            self.development_private_root, actor, enabled=self.development_probability_enabled,
                        ))
                    return
                if parsed.path == "/api/development-calibration/freeze" and self.development_campaign_enabled:
                    actor = self._development_actor()
                    if actor is None:
                        self._json(401, {"error": "actor session expired or unavailable"})
                    elif actor["role"] != "operator":
                        self._json(403, {"error": "calibration freeze requires an operator"})
                    else:
                        self._json(200, development_calibration_freeze_proposal(self.development_private_root))
                    return
                if parsed.path == "/api/development-calibration/next" and self.development_campaign_enabled:
                    actor = self._development_actor()
                    if actor is None:
                        self._json(401, {"error": "actor session expired or unavailable"})
                    else:
                        self._json(200, development_calibration_next(self.development_private_root, actor))
                    return
                if parsed.path == "/api/development-calibration/verify-next" and self.development_campaign_enabled:
                    actor = self._development_actor()
                    if actor is None:
                        self._json(401, {"error": "actor session expired or unavailable"})
                    elif actor["role"] != "verifier":
                        self._json(403, {"error": "independent verification requires a verifier session"})
                    else:
                        self._json(200, development_calibration_verification_next(
                            self.development_private_root, actor))
                    return
                self._json(403, {"error": "development review is awaiting guided authorization"})
                return
            if parsed.path == "/":
                payload = HTML.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers(); self.wfile.write(payload); return
            if parsed.path == "/api/next":
                query = parse_qs(parsed.query)
                reviewer = query.get("reviewer", [""])[0]
                queue = query.get("queue", ["probability"])[0]
                review_pass = query.get("pass", ["first"])[0]
                if queue == "probability" and review_pass == "first":
                    self._json(405, {"error": "First-pass items require a POST to the assignment claim endpoint."})
                    return
                with state_transaction(self.state_dir):
                    item, message = next_item(self.frame, self.design, self.state_dir, reviewer, queue=queue, review_pass=review_pass)
                    progress = review_progress(self.frame, self.design, self.state_dir, reviewer, queue=queue, review_pass=review_pass)
                self._json(200, {"item": item, "statusMessage": message, "allowedPOS": sorted(VALID_POS), "progress": progress}); return
            if parsed.path == "/api/adjudication-next":
                query = parse_qs(parsed.query)
                reviewer = query.get("reviewer", [""])[0]
                with state_transaction(self.state_dir):
                    item, first, second, message = next_adjudication_item(
                        self.frame, self.design, self.state_dir, reviewer
                    )
                    progress = review_progress(self.frame, self.design, self.state_dir, reviewer, queue="adjudication", review_pass="first")
                self._json(200, {
                    "item": item,
                    "firstAnswer": first,
                    "secondAnswer": second,
                    "statusMessage": message,
                    "allowedPOS": sorted(VALID_POS),
                    "progress": progress,
                }); return
            self._json(404, {"error": "not found"})
        except Exception as error:
            if self.development_private_root is not None:
                payload = {"error": "Selected development inputs failed validation. Check the private package with the operator inventory tool."}
                if isinstance(error, JSONLJournalIntegrityError):
                    payload["journalRecovery"] = error.recovery_state
                self._json(422, payload)
                return
            payload = {"error": str(error)}
            if isinstance(error, JSONLJournalIntegrityError):
                payload["journalRecovery"] = error.recovery_state
            self._json(400, payload)

    def do_POST(self) -> None:  # noqa: N802
        try:
            if self.development_private_root is not None:
                if self.development_probability_enabled and self.path.startswith("/api/development-probability/"):
                    self._development_probability_post()
                    return
                regeneration_actions = {
                    "/api/development-regeneration/prepare": ("preparation", prepare_development_regeneration),
                    "/api/development-regeneration/select": ("selection", select_development_regeneration),
                    "/api/development-fidelity-review/prepare": (
                        "fidelity review preparation", prepare_development_fidelity_review,
                    ),
                }
                if self.development_campaign_enabled and self.path in regeneration_actions:
                    actor = self._development_actor()
                    operation, action = regeneration_actions[self.path]
                    if actor is None:
                        self._json(401, {"error": "actor session expired or unavailable"})
                    elif actor["role"] != "operator" or not self._development_action_allowed():
                        self._json(403, {"error": f"regeneration {operation} requires a same-origin operator action"})
                    elif self._body() != {}:
                        raise ValueError(f"regeneration {operation} uses the canonical campaign package")
                    else:
                        self._json(200, action(self.development_private_root, actor))
                    return
                if self.development_campaign_enabled and self.path == "/api/development-calibration/freeze":
                    actor = self._development_actor()
                    if actor is None:
                        self._json(401, {"error": "actor session expired or unavailable"})
                    elif actor["role"] != "operator":
                        self._json(403, {"error": "calibration freeze requires an operator"})
                    elif not self._development_action_allowed():
                        self._json(403, {"error": "calibration freeze requires a same-origin operator action"})
                    else:
                        self._json(200, freeze_development_calibration(
                            self.development_private_root, actor, self._body()))
                    return
                operations = {
                    "/api/development-calibration/register": "register",
                    "/api/development-calibration/timer": "timer",
                    "/api/development-calibration/submit": "submit",
                }
                if self.development_campaign_enabled and self.path in operations:
                    actor = self._development_actor()
                    if actor is None:
                        self._json(401, {"error": "actor session expired or unavailable"})
                    elif actor["role"] != "reviewer":
                        self._json(403, {"error": "calibration exercise requires a reviewer"})
                    else:
                        self._json(200, development_calibration_mutation(
                            self.development_private_root, actor, operations[self.path], self._body()
                        ))
                    return
                if self.development_campaign_enabled and self.path == "/api/development-calibration/qualify":
                    actor = self._development_actor()
                    if actor is None:
                        self._json(401, {"error": "actor session expired or unavailable"})
                    elif actor["role"] != "verifier":
                        self._json(403, {"error": "independent qualification requires a verifier"})
                    else:
                        self._json(200, development_calibration_qualify(
                            self.development_private_root, actor, self._body()))
                    return
                if self.path in {"/api/development-start", "/api/development-prepare-calibration"} \
                        and self.development_campaign_enabled:
                    if not self._development_action_allowed():
                        self._json(403, {"error": "development setup requires a same-origin operator action"})
                        return
                    if self.path == "/api/development-start":
                        self._json(200, start_development_campaign(self.development_private_root))
                    elif not development_campaign_status(self.development_private_root)["started"]:
                        self._json(422, {"error": "Start the development campaign before preparing calibration."})
                    elif not (self.development_private_root / "independent-diagnostic-reference.json").exists():
                        self._json(409, {"error": "Independent EN/DE diagnostic references and verification evidence must be supplied and approved before calibration preparation."})
                    else:
                        self._json(200, prepare_development_calibration(self.development_private_root))
                    return
                self._json(403, {"error": "development review is awaiting guided authorization"})
                return
            value = self._body()
            if self.path == "/api/reviewer":
                result = register_reviewer(self.state_dir, value.get("reviewerID", ""), value.get("languages", []), value.get("ontologyAcknowledged")); self._json(200, result); return
            if self.path == "/api/qualification":
                result = record_reviewer_qualification(
                    self.frame,
                    self.design,
                    self.state_dir,
                    reviewer_id=value.get("reviewerID", ""),
                    language=value.get("language", ""),
                    calibration_item_ids=value.get("calibrationItemIDs", []),
                    calibration_result=value.get("calibrationResult", ""),
                    calibration_reference_sha256=value.get("calibrationReferenceSHA256", ""),
                    limitations=value.get("limitations", []),
                ); self._json(200, result); return
            if self.path == "/api/session":
                assignment_id = value.get("assignmentID")
                if assignment_id is not None and (not isinstance(assignment_id, str) or not assignment_id):
                    raise ValueError("invalid assignment ID")
                result = record_timer_event(self.state_dir, self.design, value.get("reviewerID", ""),
                                            value.get("action", ""), assignment_id=assignment_id); self._json(200, result); return
            if self.path == "/api/first-pass/claim":
                reviewer = value.get("reviewerID", "")
                result = claim_first_pass_item(self.frame, self.design, self.state_dir, reviewer,
                                               resume=value.get("resume") is True)
                self._json(200, result); return
            if self.path == "/api/first-pass/renew":
                result = renew_first_pass_assignment(self.state_dir, self.design, value.get("reviewerID", ""),
                                                     value.get("assignmentID", ""))
                self._json(200, result); return
            if self.path == "/api/submit":
                if value.get("queue") == "probability" and value.get("pass") == "first":
                    assignment_id = value.get("assignmentID")
                    if not isinstance(assignment_id, str) or not assignment_id:
                        raise ValueError("first-pass submission requires an assignment ID")
                    result = submit_first_pass_assignment(self.frame, self.design, self.state_dir, value, assignment_id, advance=True)
                else:
                    result = save_submission(self.frame, self.design, self.state_dir, value)
                self._json(200, result); return
            if self.path == "/api/adjudicate":
                self._json(200, save_adjudication(self.frame, self.design, self.state_dir, value)); return
            self._json(404, {"error": "not found"})
        except Exception as error:
            if self.development_private_root is not None:
                payload = {"error": "Development campaign inputs or state failed validation. Check the private package with the operator inventory tool."}
                if isinstance(error, JSONLJournalIntegrityError):
                    payload["journalRecovery"] = error.recovery_state
                self._json(422, payload)
                return
            payload = {"error": str(error)}
            if isinstance(error, JSONLJournalIntegrityError):
                payload["journalRecovery"] = error.recovery_state
            self._json(400, payload)

    def log_message(self, format: str, *args) -> None:
        return


def configured_review_handler(*, private_root: Path | None = None,
                              campaign_enabled: bool = False,
                              probability_enabled: bool | None = None,
                              frame: dict | None = None, design: dict | None = None,
                              state_dir: Path | None = None) -> type[ReviewHandler]:
    """Bind state to one HTTP server, avoiding cross-server configuration leakage."""
    class ConfiguredReviewHandler(ReviewHandler):
        pass

    if campaign_enabled and private_root is None:
        raise ValueError("development campaign requires a selected private root")
    if probability_enabled is None:
        probability_enabled = campaign_enabled
    if probability_enabled and not campaign_enabled:
        raise ValueError("guided probability review requires an enabled development campaign")
    ConfiguredReviewHandler.development_private_root = private_root
    ConfiguredReviewHandler.development_campaign_enabled = campaign_enabled
    ConfiguredReviewHandler.development_probability_enabled = probability_enabled
    ConfiguredReviewHandler.development_action_token = secrets.token_urlsafe(32) if campaign_enabled else ""
    if private_root is None:
        if frame is None or design is None or state_dir is None:
            raise ValueError("legacy review server requires frame, design and state directory")
        ConfiguredReviewHandler.frame = frame
        ConfiguredReviewHandler.design = design
        ConfiguredReviewHandler.state_dir = state_dir
    return ConfiguredReviewHandler


class IPv6ReviewHTTPServer(ThreadingHTTPServer):
    address_family = socket.AF_INET6


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--frame", type=Path)
    parser.add_argument("--bundle-index", type=Path, help="private documentID to sample bundle path JSON")
    parser.add_argument("--design", type=Path)
    parser.add_argument("--state-dir", type=Path)
    parser.add_argument("--development-preflight-root", type=Path,
                        help="private development root for the read-only setup preflight")
    parser.add_argument("--development-campaign", action="store_true",
                        help="enable a private setup campaign with Start/Resume")
    parser.add_argument("--verify-development-calibration-authorization", action="store_true",
                        help="verify and freeze independent signed development calibration approval")
    parser.add_argument("--calibration-authorization", type=Path)
    parser.add_argument("--calibration-signature", type=Path)
    parser.add_argument("--calibration-verifier-key", type=Path)
    parser.add_argument("--trusted-calibration-verifier-key-sha256")
    parser.add_argument("--export-development-probability-proposal", action="store_true",
                        help="print the current private proposal for independent approval")
    parser.add_argument("--admit-development-probability", action="store_true",
                        help="verify and persist distinct signed probability authority")
    parser.add_argument("--development-fidelity-signoff", type=Path)
    parser.add_argument("--development-fidelity-signature", type=Path)
    parser.add_argument("--probability-authorization", type=Path)
    parser.add_argument("--probability-signature", type=Path)
    parser.add_argument("--issue-development-actor-session", action="store_true",
                        help="issue a short-lived role-bound invitation after signed calibration approval")
    parser.add_argument("--issue-development-probability-actor-session", action="store_true",
                        help="issue an invitation bound to current signed probability admission")
    parser.add_argument("--actor-authorization", type=Path,
                        help="the exact signed authorization file previously independently verified")
    parser.add_argument("--actor-id")
    parser.add_argument("--actor-role", choices=["operator", "verifier", "reviewer", "first", "second", "adjudicator"])
    parser.add_argument("--actor-language", choices=["en", "de"])
    parser.add_argument("--actor-session-lifetime", type=int, default=900)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--register-reviewer")
    parser.add_argument("--languages")
    parser.add_argument("--qualify-reviewer")
    parser.add_argument("--qualification-language", choices=["en", "de"])
    parser.add_argument("--calibration-item", action="append")
    parser.add_argument(
        "--calibration-result",
        choices=["passedKnownReferenceCalibration", "didNotPassKnownReferenceCalibration"],
    )
    parser.add_argument("--calibration-reference-sha256")
    parser.add_argument("--qualification-limitation", action="append")
    parser.add_argument("--seal-first-pass", action="store_true")
    parser.add_argument("--export-human-log", type=Path)
    parser.add_argument("--export-calibration", type=Path)
    parser.add_argument("--import-calibration", type=Path)
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "::1", "localhost"}:
        parser.error("review interface may bind only to loopback")
    server_type = IPv6ReviewHTTPServer if args.host == "::1" else ThreadingHTTPServer
    display_host = "[::1]" if args.host == "::1" else args.host
    probability_inputs = (args.development_fidelity_signoff, args.development_fidelity_signature,
                          args.probability_authorization, args.probability_signature)
    if args.export_development_probability_proposal or args.admit_development_probability:
        if args.export_development_probability_proposal == args.admit_development_probability \
                or args.development_preflight_root is None or not all(probability_inputs[:2]) \
                or (args.admit_development_probability and not all(probability_inputs)) \
                or (args.export_development_probability_proposal and any(probability_inputs[2:])) \
                or args.development_campaign or args.verify_development_calibration_authorization \
                or args.issue_development_actor_session or args.issue_development_probability_actor_session:
            parser.error("select one development probability operation with its required signed evidence")
    elif any(probability_inputs):
        parser.error("probability evidence inputs require a development probability operation")
    if args.development_preflight_root is not None:
        verification_inputs = (args.calibration_authorization, args.calibration_signature,
                               args.calibration_verifier_key,
                               args.trusted_calibration_verifier_key_sha256)
        if args.verify_development_calibration_authorization and not all(verification_inputs):
            parser.error("signed calibration verification requires authorization, signature, verifier key and trusted verifier key SHA256")
        if not (args.verify_development_calibration_authorization or args.issue_development_actor_session) \
                and any(verification_inputs):
            parser.error("signed calibration inputs require verification or actor session issuance")
        session_inputs = (args.actor_authorization, args.actor_id, args.actor_role, args.actor_language)
        if args.issue_development_probability_actor_session:
            if not all(session_inputs[1:]) or args.actor_authorization \
                    or args.actor_role not in {"first", "second", "adjudicator"} \
                    or args.issue_development_actor_session or args.verify_development_calibration_authorization \
                    or args.development_campaign or any(verification_inputs):
                parser.error("probability actor session requires actor ID, probability role, language and selected development root")
        elif args.issue_development_actor_session:
            if not all((*session_inputs[:3], args.calibration_signature,
                        args.calibration_verifier_key,
                        args.trusted_calibration_verifier_key_sha256)) \
                    or args.actor_role not in {"operator", "verifier", "reviewer"} \
                    or args.calibration_authorization \
                    or args.verify_development_calibration_authorization \
                    or args.development_campaign:
                parser.error("actor session issuance requires signed authorization, signature, pinned verifier key, actor ID, role and selected development root")
        elif any(session_inputs) or args.actor_session_lifetime != 900:
            parser.error("actor session inputs require an actor session issuance operation")
        if any((args.frame, args.bundle_index, args.design, args.state_dir)) or any((
            args.register_reviewer, args.qualify_reviewer, args.seal_first_pass,
            args.export_human_log, args.export_calibration, args.import_calibration,
            args.languages, args.qualification_language, args.calibration_item,
            args.calibration_result, args.calibration_reference_sha256,
            args.qualification_limitation,
        )):
            parser.error("development preflight cannot be combined with review state or mutations")
        private_root = args.development_preflight_root
        if any(part.is_symlink() for part in (private_root, *private_root.parents)) \
                or not private_root.resolve().is_dir() \
                or "confirmatory" in (part.casefold() for part in private_root.resolve().parts):
            parser.error("select an existing private development root")
        if args.export_development_probability_proposal:
            proposal = development_probability_proposal(private_root, *probability_inputs[:2])
            print(json.dumps(proposal, ensure_ascii=False, indent=2, sort_keys=True))
            return 0
        if args.admit_development_probability:
            admission = admit_development_probability(private_root, *probability_inputs)
            print(f"verified signed probability admission: {admission['admissionSHA256']}")
            return 0
        if args.verify_development_calibration_authorization:
            result = verify_development_calibration_authorization(
                private_root, args.calibration_authorization, args.calibration_signature,
                args.calibration_verifier_key, args.trusted_calibration_verifier_key_sha256,
            )
            print(f"verified signed calibration authorization: {result['verificationSHA256']}")
            return 0
        if args.issue_development_probability_actor_session:
            token = issue_development_probability_actor_session(
                private_root, args.actor_id, args.actor_role, args.actor_language,
                lifetime_seconds=args.actor_session_lifetime,
            )
            print(f"probability actor invitation fragment: #session={token}")
            return 0
        if args.issue_development_actor_session:
            token = issue_development_actor_session(
                private_root, args.actor_authorization, args.actor_id,
                args.actor_role, args.actor_language,
                signature=args.calibration_signature,
                verifier_key=args.calibration_verifier_key,
                trusted_key_sha256=args.trusted_calibration_verifier_key_sha256,
                lifetime_seconds=args.actor_session_lifetime,
            )
            print(f"actor invitation fragment: #session={token}")
            return 0
        with development_server_lease(private_root) if args.development_campaign else nullcontext():
            server = server_type((args.host, args.port), configured_review_handler(
                private_root=private_root, campaign_enabled=args.development_campaign))
            url = f"http://{display_host}:{server.server_port}/"
            print(f"development audit setup: {url}", flush=True)
            if not args.no_browser:
                webbrowser.open_new_tab(url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                server.server_close()
        return 0
    if args.development_campaign:
        parser.error("--development-campaign requires --development-preflight-root")
    if args.verify_development_calibration_authorization or args.issue_development_actor_session \
            or args.issue_development_probability_actor_session or any((
        args.calibration_authorization, args.calibration_signature,
        args.calibration_verifier_key, args.trusted_calibration_verifier_key_sha256,
        args.actor_authorization, args.actor_id, args.actor_role,
        args.actor_language, args.actor_session_lifetime != 900,
    )):
        parser.error("development calibration authorization and actor sessions require --development-preflight-root")
    if not all((args.frame, args.bundle_index, args.design, args.state_dir)):
        parser.error("review requires --frame, --bundle-index, --design and --state-dir")
    frame = json.loads(args.frame.read_text(encoding="utf-8")); validate_frame(frame)
    validate_frame_source_bundles(frame, json.loads(args.bundle_index.read_text(encoding="utf-8")))
    design = json.loads(args.design.read_text(encoding="utf-8")); validate_design(frame, design)
    existing_calibration = imported_calibration(args.state_dir)
    if existing_calibration is not None:
        validate_calibration_evidence(existing_calibration, frame, design)
    if args.import_calibration:
        evidence = json.loads(args.import_calibration.read_text(encoding="utf-8"))
        imported = import_calibration_evidence(frame, design, args.state_dir, evidence)
        print(f"imported calibration: {imported['calibrationEvidenceSHA256']}")
        return 0
    if args.export_calibration:
        evidence = export_calibration_evidence(frame, design, args.state_dir, args.export_calibration)
        print(f"sealed calibration: {evidence['calibrationEvidenceSHA256']}")
        return 0
    if args.register_reviewer:
        languages = [value.strip() for value in (args.languages or "").split(",") if value.strip()]
        register_reviewer(args.state_dir, args.register_reviewer, languages, True)
        print(f"registered reviewer {args.register_reviewer}")
        return 0
    if args.qualify_reviewer:
        if not args.qualification_language or not args.calibration_item \
                or not args.calibration_result or not args.calibration_reference_sha256:
            parser.error(
                "--qualify-reviewer requires --qualification-language, --calibration-item, "
                "--calibration-result and --calibration-reference-sha256"
            )
        value = record_reviewer_qualification(
            frame,
            design,
            args.state_dir,
            reviewer_id=args.qualify_reviewer,
            language=args.qualification_language,
            calibration_item_ids=args.calibration_item,
            calibration_result=args.calibration_result,
            calibration_reference_sha256=args.calibration_reference_sha256,
            limitations=args.qualification_limitation or [],
        )
        print(f"recorded reviewer qualification: {value['status']}")
        return 0
    if args.seal_first_pass:
        seal = seal_first_pass(design, args.state_dir)
        print(f"sealed first-pass roster: {seal['rosterSealSHA256']}")
        return 0
    if args.export_human_log:
        value = export_human_label_log(frame, design, args.state_dir, args.export_human_log)
        print(f"wrote private human-label log: {value['humanLabelLogSHA256']}")
        return 0
    handler = configured_review_handler(frame=frame, design=design, state_dir=args.state_dir)
    server = server_type((args.host, args.port), handler)
    print(f"blind representative-book review UI: http://{display_host}:{server.server_port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
