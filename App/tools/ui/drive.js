'use strict';
let mirrorBusy=false,mirrorEpoch=0,exportSelection=[],exportKey='';
let exportFolders=null,folderRequest=0,originalCharacter='';
const driveOps=['rescan','exportChoose','changeExportFolder','sendExport','useExportText','cloneExport'];
function whoOptions(value,empty){
    return option('',empty,value)+D.cast.map(p=>option(p.key,p.name+(p.jp&&p.jp!==p.name?'  ·  '+p.jp:'')+(p.location?'  ·  '+p.location:''),value)).join('')
}
function applyMirror(data){
    const before=D.cast;
    D.drive=data;
    D.cast=[...data.folders].sort((a,b)=>a.name.localeCompare(b.name));
    if(!before||JSON.stringify(before)!==JSON.stringify(D.cast)){
        photoMap=new Map();photoPending=new Map();
    }
}
function mirrorSummary(){
    const d=D.drive;
    if(d.state==='ready')return `${plural(d.tracks.length,'export')} · ${plural(D.cast.length,'character')} · ${plural(d.locations.length,'location')}${d.offline?' · '+d.offline+' offline':''}`;
    if(mirrorBusy)return 'Checking character folders…';
    if(d.state==='cached')return 'Offline · Cached names and thumbnails. Reconnect to play exports.';
    return d.message||'Checking character folders…'
}
async function scanDrive(force){
    if(mirrorBusy||!D)return;
    const epoch=mirrorEpoch;
    mirrorBusy=true;
    const old=D.drive;
    try{
        const data=await api('scanDrive',{force});
        if(epoch!==mirrorEpoch)return;
        applyMirror(data);
        const changed=old.state!==data.state||old.message!==data.message||JSON.stringify(old.folders)!==JSON.stringify(data.folders)||JSON.stringify(old.tracks)!==JSON.stringify(data.tracks);
        if(changed&&screen==='exports'&&!$('#pop').open&&!selectedIds.size)renderList();
        if(changed&&screen==='samples'&&$('#rows'))renderRows();
        if(changed&&screen==='record'&&$('#sampleChoices'))samplePicker();
        if(force)toast(data.state==='ready'?mirrorSummary():data.message,data.state!=='ready')
    }finally{
        mirrorBusy=false;
        if($('#mirrorSummary'))$('#mirrorSummary').textContent=mirrorSummary()
    }
}
function exportDialog(all){
    exportFolders=null;
    exportSelection=all?take.tracks.map(r=>r.index):[take.tracks[track].index];
    const v=byKey(clones,take.options.voice);
    exportKey=take.options.engine==='Base'?[v?.who,take.options.who].find(k=>person(k)?.connected)||'':'';
    originalCharacter=exportKey;
    if(!D.cast.some(c=>c.connected)){
        modal('Connect your character folders',`<p>${esc(D.drive.message||'Choose the folder containing your characters before exporting a recording.')}</p><div class="foot">${btn('settings','Open Settings','btn','sliders')}${btn('rescan','Refresh','primary','refresh')}</div>`);return
    }
    modal('Export to character',`<p>${exportSelection.length===1?esc(clipTitle(take.job,take.tracks[track])):plural(exportSelection.length,'recording')} · MP3</p>
        <div class="search">${icon('search')}<input type="search" id="exportQuery" aria-label="Find a character" placeholder="Find a character"></div>
        <div class="personList"></div>
        <div id="exportFolders" hidden>
            <label for="exportFolder">Export folder</label>
            <div class="flex"><select class="fill" id="exportFolder"></select>${btn('changeExportFolder','Change folder','btn','folder')}</div>
            <small id="exportPath" class="copy break"></small>
            <small id="exportHint" class="break" role="status"></small>
        </div>
        <div class="foot spread"><div id="destination" class="fill"></div>${btn('sendExport','Continue','primary','next')}</div>`);
    $('#exportQuery').oninput=renderPeople;$('#exportFolder').onchange=showDestination;
    $('#exportQuery').focus();return renderPeople()
}
function renderPeople(){
    const query=fold($('#exportQuery').value);
    const list=D.cast.filter(c=>c.connected&&fold([c.name,c.jp,c.location].join(' ')).includes(query));
    if(query&&!list.some(p=>p.key===exportKey))exportKey='';
    $('.personList').innerHTML=list.map(c=>`<button class="pickRow ${c.key===exportKey?'chosen':''}" data-act="exportChoose" ${keyAttr(c.key)}>${avatar(c)}<div class="fill"><b>${esc(c.name)}</b><small class="break">${esc([c.jp,c.location].filter(Boolean).join(' · '))}</small></div>${c.key===exportKey?icon('check'):''}</button>`).join('')||'<p>No characters found.</p>';
    portraits();
    if(exportFolders?.who===exportKey)return;
    exportFolders=null;
    ++folderRequest;
    $('#exportFolders').hidden=true;
    $('#destination').innerHTML=exportKey?'<small>Checking folders…</small>':'<small>Select a character.</small>';
    $('[data-act="sendExport"]').disabled=true;
    if(exportKey)return loadExportFolders()
}
function selectedFolder(){
    return exportFolders?.options.find(o=>o.key===$('#exportFolder')?.value)
}
async function loadExportFolders(browse=false){
    const who=exportKey,id=++folderRequest,panel=$('#exportFolders');
    const current=selectedFolder();
    const start=current?.key?current.path:exportFolders?.start||'';
    let data;
    try{data=await api(browse?'pickExportFolder':'exportFolders',{who},start)}
    catch(e){
        if(id===folderRequest&&panel.isConnected&&$('#pop').open){
            if(!browse)$('#destination').textContent='Choose the character again to retry.';
            error(e)
        }
        return
    }
    if(!data||id!==folderRequest||who!==exportKey||!panel.isConnected||!$('#pop').open)return;
    exportFolders={...data,who};
    const groups=data.options.filter(o=>o.kind==='group').sort((a,b)=>a.name.localeCompare(b.name,undefined,{numeric:true}));
    const title=o=>o.name.replace(/^\d+\s*[-–—]\s*(?=\S)/,'');
    const labels=groups.map(title);
    const options=groups.map((o,i)=>option(o.key,labels.indexOf(labels[i])===labels.lastIndexOf(labels[i])?labels[i]:o.name,data.selected));
    const custom=data.options.find(o=>!['default','group'].includes(o.kind));
    $('#exportFolder').innerHTML=option('','Voice (default)',data.selected)+
        (groups.length?' <optgroup label="Folders">'+options.join('')+'</optgroup>':'')+
        (custom?option(custom.key,'Custom · '+custom.name,data.selected):'');
    panel.hidden=false;
    showDestination()
}
function destinationNotice(folder){
    const name=characterName(exportKey);
    switch(folder.kind){
    case 'default':return 'This saves directly in Voice. Apps that require a subfolder may skip these files.';
    case 'unlisted':return 'Studio doesn’t list files in this folder under Exports.';
    case 'other':return `This destination is outside ${name}’s folder. The copy may appear under another character.`;
    case 'external':return `This destination is outside all character locations. The copy won’t appear in Exports.`;
    default:return ''
    }
}
function showDestination(){
    const folder=selectedFolder();
    $('#exportPath').textContent=folder.path;
    const hint=$('#exportHint');
    hint.textContent=destinationNotice(folder);
    hint.hidden=!hint.textContent;
    hint.classList.toggle('warn',!['default','group'].includes(folder.kind));
    $('#destination').innerHTML=`<b class="break">${esc(characterName(exportKey))}</b>`;
    $('[data-act="sendExport"]').disabled=false
}
async function sendExport(){
    const folder=selectedFolder(),button=$('[data-act="sendExport"]');
    if(!folder||!button||button.disabled)return;
    const outside=['external','other'].includes(folder.kind);
    const changedOwner=originalCharacter&&originalCharacter!==exportKey;
    const data={job:take.job,indices:exportSelection,who:exportKey,choice:folder.key};
    button.disabled=true;
    try{
        const confirmed=await api('destination',data);
        if(!button.isConnected||!$('#pop').open||folder!==selectedFolder())return;
        if(confirmed!==folder.path)throw Error('The destination changed. Select the character again.');
        const title=folder.kind==='external'?'Export outside all character locations?':
            outside?'Export outside this character’s folder?':'Export '+plural(exportSelection.length,'recording')+'?';
        const note=changedOwner?`You selected ${characterName(exportKey)} instead of ${characterName(originalCharacter)}. The original pairing will stay the same.`:'';
        const detail=[outside?destinationNotice(folder):note,confirmed,
            outside?'':'Studio skips identical files and keeps existing exports.'].filter(Boolean).join('\n\n');
        if(await ask(title,detail,outside?'Export anyway':'Export')!=='yes')return;
        const r=await run('Exporting','Checking each copy',()=>api('publish',{...data,confirmed,outsideConfirmed:outside}));
        if(folder.kind!=='external')await scanDrive(false);
        toast(`${plural(r.added.length,'file')} exported${r.skipped?' · '+r.skipped+' already there':''}.`,false,!!folder.key)
    }finally{if(button.isConnected)button.disabled=false}
}
function viewExport(t){
    const c=person(t.who);
    modal(t.title,`
        <div class="flex">${avatar(c)}<div class="fill"><b>${esc(characterName(t.who))}</b><small class="break copy">${esc([t.collection,t.file].filter(Boolean).join(' / '))}</small></div>
        ${t.available?playBtn({kind:'drive',id:t.id},t.title):''}</div>
        ${t.text?`<div class="box"><p class="jp copy">${esc(t.text)}</p>${t.translation?`<p class="copy">${esc(t.translation)}</p>`:''}${t.caption?`<p class="small copy">${esc(t.caption)}</p>`:''}</div>`:''}
        ${!t.available?`<p>${t.connected?'Open the voice folder to play files over 16 MiB.':'Reconnect this location to play this file.'}</p>`:''}
        <div class="row wrap">${t.connected?btn('folder','Open voice folder','btn slim','folder','',`data-who="${esc(t.who)}" data-export-id="${t.collection?esc(t.id):''}"`):''}
        ${t.connected?btn('moveExports','Move to…','btn slim','folder','',keyAttr(t.id)):''}
        ${t.text?btn('useExportText','Use script','btn slim','edit','',keyAttr(t.id)):''}
        ${t.available?btn('cloneExport','Clone voice','solid slim','wave','',keyAttr(t.id)):''}</div>`);
    portraits()
}
async function driveAction(a,k,b){
    switch(a){
    case 'rescan':{
        if($('#pop').open)close();
        selectedIds.clear();await scanDrive(true);if(screen==='exports')renderList();return
    }
    case 'exportChoose':exportKey=k;exportFolders=null;return renderPeople();
    case 'changeExportFolder':return loadExportFolders(true);
    case 'sendExport':return sendExport();
    case 'cloneExport':return importVoice('fromClip',{kind:'drive',id:k},null,D.drive.tracks.find(t=>t.id===k).title);
    case 'useExportText':{
        const t=D.drive.tracks.find(t=>t.id===k);
        return loadForm({options:{...defaults(),voice:clones.find(c=>c.who===t.who)?.key||prefs.lastSample||'',lines:t.text,translation:t.translation||'',caption:t.caption||'',lang:D.languages.includes(t.lang)?t.lang:'Japanese',title:t.title}})
    }
    }
}
