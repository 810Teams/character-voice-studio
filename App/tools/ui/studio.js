'use strict';
const $=s=>document.querySelector(s), $$=s=>Array.from(document.querySelectorAll(s));
const paths={
 trash:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
 more:'M4 12h.1M12 12h.1M20 12h.1M4 11v2m8-2v2m8-2v2',
 wave:'M3 9v6M7 5v14M12 2v20M17 7v10M21 9v6',
 mic:'M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0zM5 10v2a7 7 0 0 0 14 0v-2M12 19v3M8 22h8',
 clone:'M3 8v8m4-12v16m4-12v8m4-11v5m0 8v2m4-7v8m-4-4h8',
 design:'M12 3l2.6 6.4L21 12l-6.4 2.6L12 21l-2.6-6.4L3 12l6.4-2.6zM20 2v5m-2.5-2.5h5M5 17v5m-2.5-2.5h5',
 library:'M3 4v16M7 4v16M11 4v16M15 5l5 15',
 search:'M17 10a7 7 0 1 0-14 0 7 7 0 0 0 14 0zM15.5 15.5L21 21',
 star:'M12 2.4l3 6.1 6.7 1-4.9 4.7 1.2 6.7-6-3.1-6 3.1 1.2-6.7-4.9-4.7 6.7-1z',
 folder:'M2 6a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2zM2 10h20',
 help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 4.5 2.6Q12 12.5 12 14m0 3v.1',
 save:'M4 3h12l5 5v12H3V3zM8 3v6h8V3M8 20v-7h8v7',
 edit:'M4 16L16 4l4 4L8 20l-5 1zM13 7l4 4',
 play:'M7 4l13 8-13 8z',pause:'M6 5h3v14H6zM15 5h3v14h-3z',stop:'M6 6h12v12H6z',
 refresh:'M4 11a8 8 0 0 1 14-5l2 3M20 4v5h-5M20 13a8 8 0 0 1-14 5l-2-3M4 20v-5h5',
 x:'M5 5l14 14M19 5L5 19',plus:'M12 5v14M5 12h14',
 download:'M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4',
 upload:'M12 16V3m-5 5 5-5 5 5M4 16v4h16v-4',
 check:'M4 12l5 5L20 6',next:'M9 5l7 7-7 7',
 export:'M12 15V3m-5 5 5-5 5 5M3 14v5a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-5',
 file:'M5 3h9l5 5v13H5zM14 3v6h5M9 13h6M9 17h5',
 shuffle:'M3 6h3c5 0 6 12 11 12h4m-3-3 3 3-3 3M3 18h3c2 0 3-2 4-3m4-6q2-3 4-3h3m-3-3 3 3-3 3',
 down:'M6 9l6 6 6-6',clock:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 6v6l4 2',
 user:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21a8 7 0 0 1 16 0',
 back:'M20 12H4m7-7-7 7 7 7',pin:'M12 22v-6m-7 0h14l-3-5V5l2-2H6l2 2v6z',
 archive:'M3 4h18v5H3zM5 9v11h14V9m-9 5h4',
 copy:'M8 8h13v13H8zM4 16H3V3h13v1',
 sliders:'M4 7h5m4 0h7M4 17h9m4 0h3M9 5h4v4H9zM13 15h4v4h-4z',
 headphones:'M3 15v-3a9 9 0 1 1 18 0v3M3 14h4v7H5a2 2 0 0 1-2-2zM21 14h-4v7h2a2 2 0 0 0 2-2z'
};
function icon(name,n=18,fill=false){return `<svg aria-hidden="true" width="${n}" height="${n}" viewBox="0 0 24 24" fill="${fill||['play','pause','stop'].includes(name)?'currentColor':'none'}" stroke="currentColor" stroke-width="${name=='wave'?2.5:1.75}" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]}"/></svg>`}
const esc=s=>String(s??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
const attr=o=>esc(JSON.stringify(o)),dur=s=>Number(s||0).toFixed(1)+'s',txt=s=>String(s||'').trim(),byKey=(a,k)=>a.find(x=>x.key===k);
const btn=(a,b,c='',d='',e='',more='')=>`<button type="button" data-act="${a}" class="${c}" ${e?`title="${esc(e)}" aria-label="${esc(e)}"`:''} ${more}>${d?icon(d,17):''}${b}</button>`;
const ib=(a,d,e,m='')=>btn(a,'','icon',d,e,m);
const option=(v,label,selected)=>`<option value="${esc(v)}" ${selected===v?'selected':''}>${esc(label)}</option>`;
const segment=(a,options,v,cl='')=>`<div class="segment ${cl}">${options.map(([k,t])=>btn(a,t,v===k?'on':'','','',`data-key="${esc(k)}" aria-pressed="${v===k}"`)).join('')}</div>`;
const titlebar=(label,ic,right='')=>`<div class="heading spread"><div class="flex"><span class="headicon">${icon(ic,20)}</span><h2>${label}</h2></div>${right}</div>`;
let serial=0,waiting=new Map(),busy=false,busyStart=0,noticeTimer,screen='samples',D,prefs,clones=[],docs=[];
const chromeBridge=window.chrome.webview;
function api(op,data={},option='',file=null){
    return new Promise((resolve,reject)=>{
        let id=++serial;
        waiting.set(id,{resolve,reject});
        const m={id,op,data,option};
        if(file)chromeBridge.postMessageWithAdditionalObjects(m,Array.isArray(file)?file:[file]);
        else chromeBridge.postMessage(m);
    });
}
chromeBridge.addEventListener('message',({data:m})=>{
    if(m.progress){
        if($('#progress'))$('#progress').textContent=m.progress;
        const cancel=$('[data-act="stopImport"]');
        if(cancel)cancel.hidden=false;
        return
    }
    const p=waiting.get(m.id);if(!p)return;
    waiting.delete(m.id);
    if(m.error)p.reject(new Error(m.error));else p.resolve(m.result);
});
function toast(message,error=false,openFolder=false){
    const inside=$('#pop').open;
    const slot=inside?$('#inlineNotice'):$('#notice');
    if(!slot)return;
    const action=openFolder?btn('folder','Open folder','btn slim','folder','',keyAttr('saved')):'';
    slot.innerHTML=`<div class="${inside?'box small':'toast'} ${error?'error':'teal'}">${esc(message)}${action}</div>`;
    slot.hidden=false;clearTimeout(noticeTimer);
    noticeTimer=setTimeout(()=>{slot.innerHTML='';if(inside)slot.hidden=true},error||openFolder?8500:4200);
}
function error(e){toast(e?.message||String(e),true)}
window.addEventListener('unhandledrejection',e=>{error(e.reason)});
window.addEventListener('error',e=>error(e.message));
function modal(title,html,wide=false,actions=''){
    const d=$('#pop');stop();d.className=wide?'wide':'';
    d.innerHTML=`<div class="heading spread"><h2>${esc(title)}</h2>${actions}${busy?'':ib('close','x','Close')}</div><div class="dialogbody">${html}<div id="inlineNotice" hidden></div></div>`;
    if(!d.open)d.showModal();d.scrollTop=0;
}
function close(){
    if(busy||editing?.saving||($('#firstSetup')&&D.settings.firstRun))return;
    releaseTransfer();
    const e=editing;
    releaseEditor();releaseBatch();stop();$('#pop').close();$('#notice').innerHTML='';
    finishReview(e)
}
$('#pop').oncancel=e=>{e.preventDefault();close()};
$('#pop').onclick=e=>{if(e.target===$('#pop')&&!hasSampleEdits()){let r=e.target.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)close()}};
function ask(title,detail,yes='Continue',no='Cancel',other='',danger=false){
    return new Promise(resolve=>{
        const el=$('#question');
        el.classList.toggle('confirmDelete',danger);
        el.innerHTML=`<h2>${esc(title)}</h2><p>${esc(detail)}</p><div class="foot flex wrap" style="justify-content:flex-end">${other?`<button value="other" class="ghost">${esc(other)}</button>`:''}<button value="no" class="btn">${esc(no)}</button><button class="primary" value="yes">${esc(yes)}</button></div>`;
        el.onclick=e=>{if(e.target.tagName=='BUTTON')el.close(e.target.value)};
        el.returnValue='no';el.onclose=()=>resolve(el.returnValue);el.showModal();
    });
}
async function run(title,desc,fn,cancel=false){
    if(busy)return;busy=true;busyStart=Date.now();
    const stopLabel=cancel==='checking'?'Cancel check':cancel==='samples'?'Stop after this sample':'Stop after this file';
    modal(title,`<div id="busy"><div class="busyrail"></div><div class="spread"><p id="progress">${esc(desc)}</p><small id="elapsed">0s</small></div><small>Working locally. You can leave this window in the background.</small>${cancel?btn('stopImport',stopLabel,'btn','','',cancel==='checking'?'hidden':''): ""}</div>`);
    const tick=setInterval(()=>{if($('#elapsed'))$('#elapsed').textContent=Math.floor((Date.now()-busyStart)/1000)+'s'},500);
    try{return await fn()}finally{clearInterval(tick);busy=false;close()}
}
let photoMap=new Map(),photoPending=new Map(),seen;
function avatar(c,large=false){
    if(!c)return `<span class="avatar">${icon('wave',large?44:21)}</span>`;
    const id=c.key+(large?'+':'');
    let img=photoMap.get(id)||photoMap.get(c.key);
    return `<span class="avatar" data-photo="${esc(id)}">${img?`<img src="${img}" alt="">`:esc(c.name.split(/\s/).map(v=>v[0]).slice(0,2).join(''))}</span>`;
}
function portraits(){
    if(!seen)seen=new IntersectionObserver(entries=>entries.forEach(async entry=>{
        if(!entry.isIntersecting)return;
        const el=entry.target,id=el.dataset.photo;
        seen.unobserve(el);
        if(!photoMap.has(id)){
            const cache=photoMap;
            if(!photoPending.has(id))photoPending.set(id,api('photo',{who:id.replace('+',''),large:id.endsWith('+')}));
            const data=await photoPending.get(id);if(cache!==photoMap)return;photoMap.set(id,data);photoPending.delete(id);
        }
        if(photoMap.get(id)&&el.isConnected)el.innerHTML=`<img src="${photoMap.get(id)}" alt="">`;
    }),{rootMargin:'120px'});
    seen.disconnect();$$('[data-photo]').forEach(el=>seen.observe(el));
}
const current=()=>byKey(D.cast,form.who), chosen=()=>byKey(clones,form.voice);
let active='',mediaId=0,clipStop=Infinity,alpha=null;
const audio=$('#audio');
function wave(bars,percent=0,color='#b6a4ff'){
    if(!bars?.length)return '';
    return `<svg preserveAspectRatio="none" viewBox="0 0 ${bars.length*4} 100" aria-hidden="true">${bars.map((h,i)=>`<rect rx="1.3" x="${4*i}" y="${50-Math.max(4,h)*.47}" width="2.6" height="${Math.max(4,h)*.94}" fill="${percent>i/bars.length?'#7de2c2':color}"/>`).join('')}</svg>`;
}
function playBtn(q,title,sm=false){
    return btn('play','',`play ${sm?'smallplay':''}`,'play','Play '+title,`data-audio="${attr(q)}" data-name="${esc(title)}"`);
}
function player(q,name,obj){
    return `<div class="playbar">${playBtn(q,name)}<div class="wave" data-seek="${attr(q)}" title="Click to seek">${wave(obj.bars)}</div><span class="time">${dur(obj.seconds)}</span></div>`;
}
function stop(){
    mediaId++;audio.pause();audio.onloadedmetadata=null;audio.removeAttribute('src');active='';clipStop=Infinity;alpha=null;
    $$('.playing').forEach(b=>{b.classList.remove('playing');b.innerHTML=b.dataset.idle||icon('play',17)});
    $('#now').innerHTML='';$('#playhead')?.remove();
    $$('.wave rect').forEach(r=>r.setAttribute('fill','#b6a4ff'));
}
audio.onended=stop;
audio.onerror=()=>{if(audio.hasAttribute('src')){stop();toast('This clip could not be played.',true)}};
function frame(){
    if(!active)return;
    if(audio.currentTime>=clipStop){stop();return}
    if($('#playhead')&&active=='selection')$('#playhead').style.left=`${audio.currentTime/source.seconds*100}%`;
    if(alpha){const pct=audio.currentTime/audio.duration;alpha.forEach((r,i)=>r.setAttribute('fill',i/alpha.length<pct?'#7de2c2':'#b6a4ff'))}
    if($('#clock'))$('#clock').textContent=dur(audio.currentTime);
    if(!audio.paused)requestAnimationFrame(frame);
}
async function play(b,from=0,force=false){
    const key=b.dataset.audio||'selection';
    if(active===key&&!force){stop();return}
    stop();let id=mediaId;
    const data=key==='selection'?source.audio:await api('play',JSON.parse(key));
    if(id!==mediaId)return;
    active=key;audio.src=data;
    if(key==='selection'){
        clipStop=end;audio.currentTime=start;
        $('#trim').insertAdjacentHTML('beforeend','<div id="playhead" class="playhead"></div>');
    }else if(from)audio.onloadedmetadata=()=>{if(mediaId===id)audio.currentTime=audio.duration*from;audio.onloadedmetadata=null};
    b.dataset.idle=b.innerHTML;b.classList.add('playing');b.innerHTML=icon('stop',17)+(b.classList.contains('play')?'':'Stop');
    const seek=b.parentElement.querySelector('.wave');
    if(seek)alpha=Array.from(seek.querySelectorAll('rect'));
    if(!$('#pop').open)$('#now').innerHTML=`<div class="flex">${icon('wave')}<b>${esc(b.dataset.name||'Selection')}</b><small id="clock">0s</small>${ib('stop','x','Stop preview')}</div>`;
    try{await audio.play();frame()}catch(e){if(id===mediaId){stop();throw e}}
}


const plural=(n,s)=>`${n} ${s}${n===1?'':'s'}`,fold=s=>String(s||'').normalize('NFKC').toLowerCase().trim();
const setPrefs=()=>api('state',prefs);
const keyAttr=k=>`data-key="${esc(k)}"`;
const person=k=>byKey(D.cast,k);
const characterName=k=>{const p=person(k);return p?[p.name,p.location].filter(Boolean).join(' · '):''};
const kindName=a=>a.kind==='designed'?'Designed':'Cloned';
const clipTitle=(job,row)=>prefs.titles?.['track/'+job+'/'+row.index]||row.title;
const pages=[['samples','Samples','wave'],['record','Record','mic'],['recordings','Recordings','library'],['exports','Exports','export']];
function updateData(result){
    for(const k of ['clones','docs','mediaTrash','issues'])if(k in result)D[k]=result[k];
    clones=D.clones;docs=D.docs;
}
async function refreshLocal(){updateData(await api('library'))}
function header(){
    const tab=['design','import'].includes(screen)?'samples':screen==='drafts'?'recordings':screen;
    $('#top').innerHTML=`<div class="brand"><div class="mark">${icon('wave',25)}</div><div><b>Voice Studio</b><small>Local text-to-speech</small></div></div>
    <nav aria-label="Studio">${pages.map(([id,name,ic])=>btn('nav',name,tab===id?'active':'',ic,'',keyAttr(id)+(tab===id?' aria-current="page"':''))).join('')}</nav>
    <div class="right">${ib('nav','trash','Trash',keyAttr('trash'))}${btn('settings','<span>Settings</span>','btn','sliders','Settings')}</div>`;
}
async function navigate(page,reset=true){
    if(busy)return false;
    if(screen==='import'&&page!=='import'&&source){
        if(await ask('Discard this selection?','Your source file stays unchanged.','Discard','Keep editing')!=='yes')return false;
        await discardSource()
    }
    if(isWriter())await remember();
    stop();if($('#pop').open)close();
    if(page!==screen)moreOpen=false;
    if(page==='record'){voiceLimit=80;voiceQuery=''}
    screen=page;header();
    if(page==='design'||page==='record'){
        setForm(page==='record'?'Base':designMode);
        renderWriter()
    }else if(page==='import')clonePage();
    else {
        if(reset)resetList();
        renderList();
        if(page==='exports')scanDrive(false).catch(error)
    }
    $('#main').scrollTop=0;
    return true
}
function defaults(engine='Base'){
    return {engine,who:engine==='CustomVoice'?'ono_anna':'',voice:'',lang:'Japanese',title:'',lines:'',translation:'',pronunciation:'',caption:'',seed:'42',style:'',method:'auto',variants:1,device:defaultDevice()}
}
let form,extra='translation',designMode='VoiceDesign',memo={},sessions={},dirty=false,recoverTimer,take=null,track=0,latestJob='',voiceQuery='',voiceLimit=80,moreOpen=false;
const isWriter=()=>screen==='record'||screen==='design';
const sessionKey=(f=form)=>f.engine==='Base'?'Record':f.engine;
function setForm(engine){
    let next=defaults(engine),key=sessionKey(next);
    form={...next,...(sessions[key]||memo[key]||{})};
    form.device=recordingDevice(form.device);
    if(engine==='Base'){
        let v=byKey(clones,form.voice)||byKey(clones,prefs.lastSample)||clones[0];
        if(!byKey(clones,form.voice)&&txt(form.lines))v=null;
        if(form.voice!==v?.key)delete form.ref_text;
        form.voice=v?.key||'';form.who=person(v?.who)?.key||'';
        if(!form.ref_text&&!v?.voiceText&&form.method==='full')form.method='auto'
    }
    if(engine==='VoiceDesign'&&!sessions[key]&&!memo[key])form.lines='おかえりなさい。今日はどんな一日だった？　ゆっくり聞かせてね。';
    dirty=!!memo[key];extra='translation';
}
function remember(){
    clearTimeout(recoverTimer);
    if(!form)return Promise.resolve();
    const k=sessionKey();
    sessions[k]={...form};
    if(dirty&&(txt(form.lines)||txt(form.style)||txt(form.title)||txt(form.translation)||txt(form.caption)||txt(form.pronunciation)))memo[k]={...form};
    else delete memo[k];
    return api('workspace',memo)
}
function changed(){
    dirty=true;clearTimeout(recoverTimer);recoverTimer=setTimeout(()=>remember().catch(error),450);
    updateCounters()
}
async function saveDraft(){
    const result=await api('saveFile',form,safeName(form.title||'New draft')+'.cuvoice');
    if(!result)return;
    dirty=false;await remember();await refreshLocal();updateCounters();toast('Saved '+result)
}
function safeName(s){
    const name=Array.from(s.replace(/[\\/:*?"<>|\x00-\x1f]/g,' ').trim()).slice(0,64).join('').replace(/[. ]+$/,'')||'Recording';
    return /^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\.|$)/i.test(name)?'_'+name:name
}
async function loadForm(data){
    if(!data)return;
    if(data.take){showTake(data.take);return}
    const o=data.options;
    const k=sessionKey(o);
    if(memo[k]&&JSON.stringify(memo[k])!==JSON.stringify(o)&&await ask('Replace the current draft?','Your saved drafts and recordings stay in place.','Replace draft')!=='yes')return;
    if(isWriter())await remember();
    sessions[k]={...o};delete memo[k];
    designMode=o.engine==='Base'?designMode:o.engine;
    if(isWriter())screen='recordings';
    await navigate(o.engine==='Base'?'record':'design');
    changed();await remember();
    if(data.notice)toast(data.notice,true)
}
async function chooseSample(key){
    const v=byKey(clones,key);
    if(!v)throw Error('Select an available sample.');
    if(screen!=='record')await navigate('record');
    delete form.ref_text;
    form.voice=key;form.who=person(v.who)?.key||'';form.method='auto';prefs.lastSample=key;
    voiceQuery='';changed();renderWriter();await setPrefs();$('#dialogue')?.focus()
}
function voiceName(o){
    if(o.engine==='VoiceDesign')return 'Designed';
    if(o.engine==='CustomVoice')return 'Designed · '+o.who.replaceAll('_',' ');
    return byKey(clones,o.voice)?.name||'Sample unavailable'
}
function sampleMatch(a,query){
    const c=person(a.who);
    return fold([a.name,a.voiceText,c?.name,c?.jp].join(' ')).includes(fold(query))
}
function pickerSamples(query){
    return orderRows(clones.filter(a=>sampleMatch(a,query)),orderByPage.samples,'samples')
}
function samplePicker(){
    const el=$('#sampleChoices');if(!el)return;
    const match=pickerSamples(voiceQuery);
    el.innerHTML=match.length?match.slice(0,voiceLimit).map(a=>`<div class="pickRow ${a.key===form.voice?'chosen':''}">
        ${playBtn({kind:'clone',voice:a.key},a.name,true)}
        <button data-act="use" ${keyAttr(a.key)} class="name sampleChoice fill" title="${esc(a.name)}">
            ${person(a.who)?avatar(person(a.who)):'<span class="avatar unpaired" aria-hidden="true">'+icon('user',16)+'</span>'}
            <span class="fill"><b class="ellipsis">${esc(a.name)}</b><small class="ellipsis">${esc(characterName(a.who)||kindName(a))} · ${dur(a.seconds)}</small></span>
        </button>
        ${a.key===form.voice?icon('check',16):''}</div>`).join('')+(match.length>voiceLimit?btn('moreSamples','Show more','ghost slim','down'):''):'<p class="small">No matching samples.</p>';
    portraits();
}
function voicePanel(){
    const a=chosen(),words=form.ref_text||a?.voiceText;
    const previous=!!a&&!!form.ref_text&&form.ref_text!==a.voiceText;
    return `<section class="panel picker">${titlebar('Voice sample','wave',btn('nav','All samples','ghost slim','library','',keyAttr('samples')))}
    ${a?`<div class="selectedVoice"><div class="flex">${a.who&&person(a.who)?avatar(person(a.who)):''}<div class="fill"><h3 class="break">${esc(a.name)}</h3><small>${esc([kindName(a),characterName(a.who)].filter(Boolean).join(' · '))}</small></div>${ib('editSample','edit','Edit sample or transcribe locally',keyAttr(a.key))}</div>
    ${player({kind:'clone',voice:a.key},a.name,a)}
    ${a.seconds>60?'<small>Long sample · Uses speech throughout for the voice and the opening passage for transcript-guided delivery.</small>':''}
    ${words?`<details class="details"><summary>${previous?'Original transcript':'Reference text'}</summary><p class="jp copy">${esc(words)}</p></details>`:''}
    ${previous?`<div class="originalWords"><small>Using the recording’s original words.</small>${btn('use',a.voiceText?'Use latest transcript':'Use audio only','slim solid','','',keyAttr(a.key))}</div>`:''}</div>`:''}
    ${clones.length?`<div class="search">${icon('search')}<input type="search" id="voiceQuery" placeholder="Find a sample" aria-label="Find a sample" value="${esc(voiceQuery)}"></div><div id="sampleChoices"></div>`:
    `<div class="starter"><div class="sigil">${icon('wave',30)}</div><h3>Choose a voice first</h3><p>Import a clip to clone a voice or describe a new one.</p>${btn('choose','Import audio','primary','upload')}${btn('design','Design a voice','btn','design')}</div>`}
    </section>`
}

function refreshRecordVoice(){
    // Preserve the script controls, cursor, undo history and open settings.
    const voice=chosen(),hasText=!!(form.ref_text||voice?.voiceText);
    const opened=$('.selectedVoice details')?.open;
    const scroll=$('#sampleChoices')?.scrollTop||0;
    form.who=person(voice?.who)?.key||'';
    if(!hasText&&form.method==='full')form.method='auto';
    $('.board .picker').outerHTML=voicePanel();
    samplePicker();
    if(opened&&$('.selectedVoice details'))$('.selectedVoice details').open=true;
    if($('#sampleChoices'))$('#sampleChoices').scrollTop=scroll;
    $('#cloneMethod').hidden=!hasText;
    $('#method').value=form.method;
    updateCounters()
}

const presetData={
    ono_anna:'Japanese · Light and lively',vivian:'Chinese · Bright and clear',serena:'Chinese · Gentle and warm',
    uncle_fu:'Chinese · Low and mellow',dylan:'Chinese · Beijing accent',eric:'Chinese · Sichuan accent',
    ryan:'English · Strong rhythm',aiden:'English · Clear midrange',sohee:'Korean · Warm and expressive'
};
const styles=[
    ['Soft conversation','A warm adult voice in a middle register. Natural conversation, gently paced, with a small breath before the last thought.'],
    ['Quick wit','A clear adult voice, quick and precise. An amused lift in the last few words, like a private joke between friends.'],
    ['Quiet confidence','A mature, low register, with steady diction and relaxed pauses. Soft-spoken and assured, at a normal speaking volume.']
];
function designPanel(){
    const built=form.engine==='CustomVoice';
    return `<section class="panel">${titlebar('Voice design','design')}
    <div class="group">
    ${segment('designMode',[['VoiceDesign','Description'],['CustomVoice','Preset']],form.engine)}
    ${built?`<div><label for="preset">Starting voice</label><select data-field="who" id="preset">${D.speakers.map(v=>option(v,v.replaceAll('_',' ')+' · '+(presetData[v]||''),form.who)).join('')}</select></div>`:''}
    <div><label for="style">${built?'Direction (optional)':'Describe the voice'}</label>
    <textarea data-field="style" id="style" maxlength="550" placeholder="A warm, soft voice. Slow, conversational delivery with a hint of amusement.">${esc(form.style)}</textarea></div>
    <div class="row wrap">${styles.map(([name],i)=>btn('style',name,'btn slim','','',keyAttr(i))).join('')}</div>
    <p class="small">Try one short line, then save the reading you like as a Designed sample. Aim for 5–12 seconds.</p>
    </div></section>`
}
function renderWriter(){
    const design=screen==='design';
    const title=design?'Design a voice':'Record';
    $('#main').innerHTML=`<div class="page writerPage"><div class="spread wrap pagehead"><div><h1>${title}</h1><p>${design?'Create a reusable voice from a description or a preset.':'Choose a sample and write your lines. You can export an MP3 with or without a character.'}</p></div>
    <div class="row">${design?btn('nav','Samples','btn','back','',keyAttr('samples')):btn('nav','Drafts','btn','file','',keyAttr('drafts'))}${btn('open','Open','btn','folder','Open a saved draft or take · Ctrl+O')}</div></div>
    <div class="board">${design?designPanel():voicePanel()}
    <div class="stack">${writer()}</div></div></div>`;
    samplePicker();renderExtra();updateCounters();
    if(latestJob){
        const d=docs.find(d=>d.job===latestJob&&sessionKey(d)===sessionKey());
        if(d&&d.clips.length){
            const clip=d.clips[0],title=clipTitle(d.job,clip);
            $('#latest').innerHTML=`<div class="takebar spread">${playBtn({kind:'take',job:d.job,i:clip.index},title)}<div class="fill"><b class="ellipsis">${esc(title)}</b><small>Latest recording</small></div>${btn('latest','Review','btn','headphones')}</div>`
        }
    }
}
function writer(){
    const design=screen==='design';
    return `<section class="panel writer">${titlebar(design?'Test line':'Script','edit',btn('save','Save draft','btn slim','save','Save a local draft · Ctrl+S'))}
    <div class="writergrid">
        <div class="titlegrid"><div><label for="title">${design?'Voice name':'Title'} <small>Optional</small></label><input id="title" data-field="title" value="${esc(form.title)}" maxlength="${design?64:70}" placeholder="${design?'Give this voice a name':'Name this recording'}"></div>
        <div><label for="language">Language</label><select id="language" data-field="lang">${D.languages.map(v=>option(v,v,form.lang)).join('')}</select></div>
        <div><label for="seed">Seed</label><div class="seedbox"><input id="seed" type="text" data-field="seed" inputmode="numeric" maxlength="10" value="${esc(form.seed)}">${btn('seed','','icon btn','shuffle','Try a new seed')}</div></div></div>
        <div><div class="spread"><label for="dialogue">Spoken dialogue</label><span class="small" id="counter"></span></div>
        <textarea id="dialogue" data-field="lines" class="jp" spellcheck="false" placeholder="Write one line of dialogue per recording…">${esc(form.lines)}</textarea>
        <div class="tip"><span id="linehint"></span>${btn('clear','Clear text','slim ghost')}</div></div>
        <details id="more" class="details" ${moreOpen||form.translation||form.caption||form.pronunciation?'open':''}><summary>Translation, pronunciation &amp; settings</summary>
        <div class="group"><div class="extras"><div class="tabs" id="extraTabs"></div><div id="extraBox"></div></div>
        <div class="flex wrap recordingOptions">
        <div class="recordingDevice"><label for="device">Recording device</label><select data-field="device" id="device" ${D.settings.devices.length===1?'disabled':''}>${deviceOptions(form.device)}</select></div>
        ${!design?`<div class="fill" id="cloneMethod" ${form.ref_text||chosen()?.voiceText?'':'hidden'}><label for="method">Cloning method</label><select id="method" data-field="method">${option('auto','Automatic',form.method)}${option('full','Audio + transcript',form.method)}${option('vector','Audio only',form.method)}</select></div>`:''}
        </div></div></details>
        <div class="spread wrap generate"><div class="flex choices"><span class="small">Readings <span id="why"></span></span><div id="variants"></div></div>
        <div class="row wrap"><small id="autosave"></small>${btn('generate',design?'Generate preview':'Generate speech','primary large','wave','Generate locally · Ctrl+Enter')}</div></div>
    </div></section><div id="latest"></div>`
}
const extras={translation:['Translation','One translation per line. Use a dash to skip a line.'],pronunciation:['Pronunciation','Enter the full spoken line in kana or other preferred spelling. Captions keep the dialogue above.'],caption:['Scene note','A note for the listener. Never spoken.']};
function renderExtra(){
    $('#extraTabs').innerHTML=Object.entries(extras).map(([k,[t]])=>btn('extra',t,`${extra===k?'on':''} ${txt(form[k])?'used':''}`,'','',`data-key="${k}"`)).join('')+'<small class="short" style="margin-left:auto;padding-bottom:10px">Optional</small>';
    $('#extraBox').innerHTML=`<textarea spellcheck="false" id="extra" aria-label="${extras[extra][0]}" data-field="${extra}" ${extra=='caption'?'maxlength="260"':''} placeholder="${extras[extra][1]}">${esc(form[extra])}</textarea>${extra==='pronunciation'&&form.engine==='Base'?'<p class="small">To switch languages within one line, try [Japanese]またね。[English]See you!</p>':''}`;
}
function lines(s){return s.split(/\r?\n/).map(x=>x.trim()).filter(Boolean)}
function updateCounters(){
    if(!$('#dialogue'))return;
    const rows=lines(form.lines),longest=rows.reduce((a,b)=>Math.max(a,Array.from(b).length),0);
    const multi=rows.length>1;
    if(multi)form.variants=1;
    $('#counter').textContent=`${multi?rows.length+' lines · ':''}${longest} / 220`;
    $('#counter').classList.toggle('warn',longest>220||rows.length>24);
    $('#linehint').textContent=longest>220?'Split the longest line into shorter sentences.':rows.length>24?'Use up to 24 lines at a time.':multi?'One recording per line':'One recording per line · Up to 24 lines';
    $('#variants').innerHTML=segment('variant',[['1','1'],['2','2'],['3','3']],String(form.variants));
    $$('#variants button').forEach((b,i)=>{b.disabled=multi&&i>0;b.title=multi?'Use one line to compare readings':(i+1)+' reading'+(i?'s with successive seeds':'')});
    $('#why').textContent=multi?'Batch':'';
    $('#autosave').textContent=dirty?'Draft':'';
    $('[data-act="generate"]').disabled=form.engine==='Base'&&!chosen();
    $$('#extraTabs button').forEach(b=>b.classList.toggle('used',!!txt(form[b.dataset.key])));
}

function trackData(){return {kind:'take',job:take.job,i:take.tracks[track].index}}
async function generate(){
    if(form.engine==='Base'&&!chosen()){$('#voiceQuery')?.focus();throw Error('Select a sample first.')}
    if(form.engine==='Base')form.who=person(chosen()?.who)?.key||'';
    if(!txt(form.lines)){$('#dialogue').focus();throw Error('Write a line of dialogue before generating.')}
    if(form.engine==='VoiceDesign'&&!txt(form.style)){$('#style').focus();throw Error('Describe the new voice before generating.')}
    stop();await remember();
    const t=await run('Generating speech','Loading Qwen3-TTS on '+deviceLabel(byKey(D.settings.devices,form.device)),()=>api('generate',form));
    dirty=false;await remember();latestJob=t.job;
    await refreshLocal();renderWriter();showTake(t)
}
function showTake(t,i=0){
    take=t;track=i;
    const o=t.options,n=t.tracks.length,row=t.tracks[i],r=row.review,v=byKey(clones,o.voice);
    const design=o.engine!=='Base';
    const who=design?null:person(o.who);
    const gpu=o.device!=='cpu'&&byKey(D.settings.devices,o.device);
    const localFirst=!(person(v?.who)?.connected||who?.connected);
    const save=btn('exportTake','Save MP3',!design&&localFirst?'primary':'btn','download');
    const toCharacter=D.cast.some(c=>c.connected)?btn('publish','Export to character',!design&&!localFirst?'primary':'btn','export'):'';
    const original=lines(o.lines)[o.variants>1?0:row.index];
    const name=clipTitle(t.job,row);
    const alt=o.variants>1;
    const missing=t.missingVoice||(o.engine==='Base'&&o.voice?.startsWith('clone-')&&!v);
    const ref=!missing&&v?{kind:'clone',voice:v.key}:null;
    modal(n>1?(alt?'Compare readings':'Review recordings'):'Review recording',`
        <div class="spread wrap"><div class="flex">${avatar(who)}<div class="fill"><b class="break">${esc(voiceName(o))}</b><p class="small">${esc(o.lang)} · ${gpu?esc(deviceType(gpu)):o.device==='cpu'?'CPU':'GPU'} · Seed ${row.seed}</p></div></div>
        ${ref?btn('play','Play reference','btn slim','headphones','Compare the reference',`data-audio="${attr(ref)}"`):''}</div>
        ${missing?'<p class="small warn">The original reference is unavailable. You can still play and export the recording or use the script with another voice.</p>':''}
        ${n>1?alt?segment('track',t.tracks.map((r,j)=>[String(j),`Reading ${r.index+1} · ${dur(r.seconds)}`]),String(i)):
          `<select id="track" aria-label="Track">${t.tracks.map((r,j)=>option(j,(r.index+1)+' · '+clipTitle(t.job,r)+' · '+dur(r.seconds),i)).join('')}</select>`:''}
        <div class="box"><h3 class="ellipsis">${esc(name)}</h3>${player(trackData(),name,row)}
        ${alt&&n>1?`<div class="spread wrap readingChoice"><small>Move the other readings to Trash</small>${btn('mediaKeep','Keep only reading '+(row.index+1),'solid slim','check','','')}</div>`:''}
        <div class="jp copy">${esc(original)}</div>${row.translation?`<p class="copy">${esc(row.translation)}</p>`:''}
        ${row.spoken!==original?`<p class="small copy">Pronunciation · ${esc(row.spoken)}</p>`:''}
        ${o.caption?`<p class="small copy">Scene note · ${esc(o.caption)}</p>`:''}</div>
        <div class="spread wrap"><div class="fill">${r?`<b class="${r.match===100?'teal':'warn'}">${r.match}% transcript match</b><p class="copy">${esc(r.heard||'No words detected')}</p>`:`<b>Check the words</b><p class="small">Compare your script with a local Whisper transcript.</p>`}</div>
        ${btn('review',r?'Check again':'Check speech','btn','check')}</div>
        ${r?`<p class="small">Listen for names, pauses and emotional delivery. The score compares words only.</p>`:''}


        <div class="flex wrap">${btn('loadSettings',t.total>n?'Use this line':missing?'Use script':'Use settings','btn slim','edit')}${btn('showFiles','Show files','btn slim','folder')}${!design?btn('fromTake','Save as sample','btn slim','clone'):''}${btn('deleteTake','Delete','danger slim','trash')}</div>
        ${o.style?`<details class="details"><summary>Direction</summary><div class="copy">${esc(o.style)}</div></details>`:''}
        <hr>
        <div class="spread wrap">
        ${n>1?`<select id="exportScope" aria-label="Recordings to export" class="compactSelect">
            <option value="one">This ${alt?'reading':'recording'}</option><option value="all">All ${n} ${alt?'readings':'recordings'}</option>
        </select>`:'<span class="small">Saved in Recordings</span>'}
        <div class="row wrap">${localFirst?toCharacter+save:save+toCharacter}${design?btn('fromTake','Save as sample','primary','design'):''}</div></div>
        <div id="savedMP3" class="spread box" role="status" hidden></div>`,true);
    if($('#track'))$('#track').onchange=e=>showTake(t,+e.target.value);
    if($('#exportScope'))$('#exportScope').onchange=e=>{
        const all=e.target.value==='all';
        $('[data-act="exportTake"]').innerHTML=icon('download',17)+(all?`Save ${n} MP3s`:'Save MP3');
        if(design){
            $('[data-act="fromTake"]').hidden=all;
            $('[data-act="exportTake"]').className=all?'primary':'btn'
        }
    };
    portraits()
}
async function saveAudio(){
    const all=$('#exportScope')?.value==='all';
    const saveButton=$('[data-act="exportTake"]');
    if(!saveButton||saveButton.disabled)return;
    saveButton.disabled=true;
    let result;
    try{
        if(D.settings.characterRoots.length&&await ask('Save outside character locations?',
            'These MP3s won’t appear in Exports.'+(D.cast.some(c=>c.connected)?' To save to a character instead, cancel and choose Export to character.':''),
            'Choose destination')!=='yes')return;
        result=all?await api('exportBatch',{job:take.job,indices:take.tracks.map(r=>r.index)}):
            await api('export',trackData(),safeName(clipTitle(take.job,take.tracks[track]))+'.mp3');
    }finally{saveButton.disabled=false}
    if(!result)return;
    const status=$('#savedMP3');
    if(!status||!saveButton.isConnected)return;
    const text=all?plural(result.files.length,'MP3'):result.files[0];
    status.innerHTML=`<span class="teal break">Saved ${esc(text)} in ${esc(result.folder)}</span>${btn('folder','Open folder','btn slim','folder','',keyAttr('saved'))}`;
    status.hidden=false;status.scrollIntoView({block:'nearest'})
}
async function review(){
    try{const r=await run('Checking speech','Loading local Whisper',()=>api('review',{job:take.job}));
        showTake(r,track)
    }catch(e){showTake(take,track);throw e}
}
async function useTake(){
    const o={...take.options},row=take.tracks[track];
    if(take.total>take.tracks.length){
        const idx=o.variants>1?0:row.index;
        o.lines=lines(o.lines)[idx];o.translation=row.translation||'';o.pronunciation=lines(o.pronunciation||'')[idx]||'';
        o.variants=1;o.title=clipTitle(take.job,row);o.seed=row.seed;
    }
    if(take.missingVoice){o.who='';o.voice='';o.method='auto';delete o.ref_text}
    await loadForm({options:o,notice:take.missingVoice?'Choose a replacement sample before recording.':''})
}
async function handle(b){
    const a=b.dataset.act,k=b.dataset.key;
    if(busy){
        if(a==='stopImport'){
            b.disabled=true;
            b.textContent=b.textContent==='Cancel check'?'Cancelling…':b.textContent==='Stop after this sample'?'Stopping after this sample…':'Stopping after this file…';
            await api('cancelImport')
        }
        return
    }
    switch(a){
    case 'nav':return navigate(k);
    case 'design':return navigate('design');
    case 'close':return close();
    case 'stop':return stop();
    case 'play':return play(b);
    case 'moreSamples':voiceLimit+=80;samplePicker();return;
    case 'use':return chooseSample(k);
    case 'open':return loadForm(await api('openFile'));
    case 'save':return saveDraft();
    case 'clear':
        if(!txt(form.lines)||await ask('Clear this script?','Clears dialogue, translation, pronunciation and scene note.','Clear')==='yes'){
            Object.assign(form,{lines:'',translation:'',pronunciation:'',caption:''});
            $('#dialogue').value='';renderExtra();changed();$('#dialogue').focus()
        }return;
    case 'seed':form.seed=String(crypto.getRandomValues(new Uint32Array(1))[0]>>>1);$('#seed').value=form.seed;changed();return;
    case 'variant':form.variants=+k;changed();return;
    case 'extra':extra=k;renderExtra();return;
    case 'style':form.style=styles[+k][1];$('#style').value=form.style;changed();return;
    case 'designMode':await remember();designMode=k;setForm(k);renderWriter();return;
    case 'generate':return generate();
    case 'latest':return showTake(await api('inspectTake',{job:latestJob}));
    case 'loadSettings':return useTake();
    case 'track':return showTake(take,+k);
    case 'review':return review();
    case 'showFiles':return api('folder',{job:take.job});
    case 'exportTake':return saveAudio();
    case 'fromTake':return importVoice('fromClip',trackData(),null,clipTitle(take.job,take.tracks[track]));
    case 'publish':return exportDialog($('#exportScope')?.value==='all');
    case 'deleteTake':case 'mediaKeep':return deleteTrack(a==='mediaKeep');
    case 'folder':return api('folder',{place:k,who:b.dataset.who||'',exportId:b.dataset.exportId||''});
    }
    if(sampleOps.includes(a))return sampleAction(a,k,b);
    if(settingsOps.includes(a))return settingsAction(a,k,b);
    if(transferOps.includes(a))return transferAction(a,b);
    if(folderOps.includes(a))return folderAction(a,k);
    if(driveOps.includes(a))return driveAction(a,k,b);
    return listAction(a,k,b)
}
document.addEventListener('click',e=>{
    const b=e.target.closest('[data-act]');
    if(b&&!b.disabled){handle(b).catch(error);return}
    const wave=e.target.closest('.wave');
    if(wave){let r=wave.getBoundingClientRect();play(wave.parentElement.querySelector('.play'),(e.clientX-r.left)/r.width,true).catch(error)}
});
document.addEventListener('input',e=>{
    const el=e.target,k=el.dataset.field;
    if(k){form[k]=el.value;changed()}
    if(el.id==='voiceQuery'){voiceQuery=el.value;voiceLimit=80;samplePicker()}
    if(el.id==='cloneName')importName=el.value;
    if(el.id==='transcript')importText=el.value;
    if(el.id==='refLang')importLanguage=el.value;
    if(el.name==='method'){importMode=el.value;$('#methods').innerHTML=methodBox()}
});
document.addEventListener('toggle',e=>{if(e.target.id==='more')moreOpen=e.target.open},true);
document.addEventListener('keydown',e=>{
    if(!busy&&$('#pop').open&&reviewKey(e))return;
    if(busy||$('#pop').open||$('#question').open)return;
    const key=e.key.toLowerCase();
    if(e.ctrlKey&&isWriter()&&['s','o','enter'].includes(key)){
        e.preventDefault();handle({dataset:{act:{s:'save',o:'open',enter:'generate'}[key]}}).catch(error);return
    }
    if(e.target.closest('textarea,input,select'))return;
    if(key==='escape')stop();
    listKey(e)
});
window.requestClose=async(manage=false)=>{
    if(busy){if($('#progress'))$('#progress').textContent='Finish the current task before closing Studio.';return}
    if($('#question').open||editing?.saving)return;
    if(hasSampleEdits()&&await ask('Close without saving this sample?','Changes in the sample editor will be lost.','Discard and close','Keep editing')!=='yes')return;
    if(source&&await ask('Discard the open selection?','The source file stays unchanged.','Close Studio')!=='yes')return;
    if(editing&&screen==='record')finishReview(editing);
    releaseEditor();releaseTransfer();
    if(isWriter())await remember();
    await setPrefs();
    if(manage===true)await api('manageDownloads');
    api('exit')
};
async function init(){
    D=await api('init');prefs=D.state;memo=D.memo;updateData(D);
    applyMirror(D.drive);
    await navigate('samples');
    await scanDrive(false);
    if(D.settings.firstRun)settings(true);
    else if(prefs.device&&prefs.device!=='cuda'&&defaultDevice()!==prefs.device)toast('Your saved GPU is unavailable. Using CPU. Choose a device in Settings → Studio.',true);
    setInterval(()=>{if(!busy&&!$('#pop').open&&!$('#question').open&&!selectedIds.size)scanDrive(false).catch(error)},60000);
}
const boot=init();
