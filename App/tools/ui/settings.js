'use strict';
const settingsOps=['settings','settingsTab','pickLocation','removePath','saveSettings','openLocation','openRoots','skipSetup','manageDownloads'];
const pathKey=s=>s.trim().replaceAll('/','\\').replace(/\\+$/,'').toLowerCase();
const parentKey=s=>pathKey(s).split('\\').slice(0,-1).join('\\');
const leaf=s=>s.split(/[\\/]/).filter(Boolean).at(-1)||s;
let pathDraft;
function recordingDevice(key){
    const list=D.settings.devices;
    if(key==='cuda')return list[0].key;
    return list.some(d=>d.key===key)?key:'cpu'
}
function defaultDevice(){
    return recordingDevice(prefs.device||(D.settings.firstRun?'cpu':'cuda'))
}
const deviceType=d=>d.key==='cpu'?'CPU':'GPU '+d.index;
const deviceLabel=d=>deviceType(d)+' · '+d.name;
function deviceOptions(key){
    return D.settings.devices.map(d=>option(d.key,deviceLabel(d),key)).join('')
}
function deviceField(first){
    const {devices,cpuBuild}=D.settings,key=defaultDevice();
    const hint=devices.length>1?'Choose a GPU for faster speech generation, or use the CPU to keep your GPU free.':
        cpuBuild?'This installation uses the CPU-only build.':'No compatible NVIDIA GPU is available. Studio will use the CPU.';
    const fallback=prefs.device&&prefs.device!=='cuda'&&prefs.device!==key;
    const choices=first?`<label for="deviceDefault">Default recording device</label>
        <select id="deviceDefault" ${devices.length===1?'disabled':''}>${deviceOptions(key)}</select>`:
        `<fieldset id="deviceDefault"><legend>Default recording device</legend>
        ${devices.map(d=>`<label class="deviceChoice">
            <input type="radio" name="defaultDevice" value="${esc(d.key)}" ${d.key===key?'checked':''}>
            <span class="deviceType">${deviceType(d)}</span>
            <span class="fill break">${esc(d.name)}</span>
            ${d.mib?`<span class="small" title="Total GPU memory">${(d.mib/1024).toFixed(1)} GiB</span>`:''}
        </label>`).join('')}</fieldset>`;
    return `<div class="deviceSettings">${choices}<small class="${fallback?'warn':''}">${fallback?'Your saved GPU is unavailable. Studio will use the CPU until you choose another device.':hint}</small></div>`
}
function selectedDevice(){
    return $('#deviceDefault input:checked, select#deviceDefault').value
}
function settings(first=false,tab='locations'){
    const d=D.settings;
    pathDraft={characterRoots:[...d.characterRoots],excludedFolders:[...d.excludedFolders]};
    modal(first?'Set up Voice Studio':'Settings',`
        ${first?`<p id="firstSetup">Your samples and recordings stay in this installation. Add character locations now or use Studio with local samples only.</p>`:
        segment('settingsTab',[['locations','Character folders'],['local','Studio'],['transfer','Transfer work']],tab,'settingsTabs')}
        <section class="settingsPage group" data-pane="locations">
            <div class="spread"><h3>Locations</h3>${btn('pickLocation','Add location','solid slim','plus','',keyAttr('characterRoots'))}</div>
            <p class="small">Add each folder that contains characters. Studio checks its immediate subfolders every minute. Names must start with a letter or number, in any language.</p>
            <div id="characterRoots" class="locationList"></div>
            <div class="spread"><h3>Excluded folders</h3>${btn('pickLocation','Exclude folder','btn slim','folder','',keyAttr('excludedFolders'))}</div>
            <div id="excludedFolders" class="locationList"></div>
            <small>Only exported audio goes into a character’s voice folder. Removing or excluding a location leaves its files in place.</small>
            ${first?deviceField(true):''}
            ${D.drive.warnings?.length?`<details class="details"><summary>Folder notices</summary><p class="warn copy">${esc(D.drive.warnings.join('\n'))}</p></details>`:''}
        </section>
        ${first?'':`<section class="settingsPage group" data-pane="local" hidden>
            <div class="spread"><h3>In this installation</h3><small id="studioVersion">Version ${esc(window.studioVersion)}</small></div>
            ${[['samples','Samples',d.assets,'App\\Assets\\Samples'],['works','Recordings & drafts',d.works,'App\\Works']].map(([k,title,path,relative])=>`<div class="spread localLocation"><div class="fill"><b>${title}</b><small class="copy break" title="${esc(path)}">${relative}</small></div>${ib('folder','folder','Open '+title,keyAttr(k))}</div>`).join('')}
            ${deviceField(false)}
            <div class="spread localLocation"><div class="fill"><b>Speech files</b><small class="break">Check your installed models or repair missing files.</small></div>
            ${btn('manageDownloads','Manage downloads','btn slim','download')}</div>
            ${D.issues.length?`<p class="warn copy">Check these files\n${esc(D.issues.join('\n'))}</p>`:''}
        </section>
        <section class="settingsPage group" data-pane="transfer" hidden>${transferPane()}</section>`}
        <div id="settingsIssue" role="alert" class="warn small" hidden></div>
        <div class="foot settingsFoot">
            ${first?btn('skipSetup','Set up later','ghost'):btn('close','Cancel','btn')}
            ${btn('saveSettings',first?'Finish setup':'Save settings','primary','check')}
        </div>`,true);
    if(first)$('#pop .heading [data-act="close"]').hidden=true;
    paintLocations();
    if(!first)settingsTab(tab);
    if(d.invalid)pathIssue('Saved locations could not be read. Choose your folders again.')
}
function pathIssue(message){
    const slot=$('#settingsIssue');
    slot.hidden=!message;slot.textContent=message
}
function settingsTab(tab){
    $$('.settingsPage').forEach(el=>el.hidden=el.dataset.pane!==tab);
    $$('.settingsTabs button').forEach(el=>{
        const current=el.dataset.key===tab;
        el.classList.toggle('on',current);el.setAttribute('aria-pressed',current)
    });
    const done=tab==='transfer'&&!optionsChanged();
    $('.settingsFoot [data-act="saveSettings"]').hidden=done;
    $('.settingsFoot [data-act="close"]').textContent=done?'Done':'Cancel';
    $('#pop').scrollTop=0
}
function paintLocations(){
    for(const key of ['characterRoots','excludedFolders']){
        const roots=key==='characterRoots',list=pathDraft[key];
        $('#'+key).innerHTML=list.map((p,i)=>{
            const index=D.settings.characterRoots.findIndex(v=>pathKey(v)===pathKey(p));
            const status=roots?D.drive.locations[index]:null;
            const params=keyAttr(key)+` data-index="${i}"`;
            return `<div class="locationRow flex">
                <span class="locIcon">${icon(roots?'folder':'user',18)}</span>
                <div class="fill"><div class="row"><b class="break">${esc(leaf(p))}</b>
                ${status?`<small class="${status.connected?'teal':'warn'}">${status.connected?plural(status.count,'character'):'Offline'}</small>`:''}</div>
                <small class="copy break">${esc(p)}</small></div>
                ${status?.connected?ib('openLocation','folder','Open '+p,keyAttr(index)):''}
                ${ib('pickLocation','edit','Change '+p,params)}
                ${ib('removePath','x',roots?'Remove location '+p:'Stop excluding '+p,params)}
            </div>`
        }).join('')||`<div class="pathEmpty small">${roots?'No locations yet. You can still create voices and recordings.':'Choose individual character folders to leave out.'}</div>`
    }
    $('[data-act="pickLocation"][data-key="excludedFolders"]').disabled=!pathDraft.characterRoots.length
}
function revisePath(key,index,path){
    const roots=key==='characterRoots',list=pathDraft[key];
    pathIssue('');
    if(path){
        if(list.some((v,i)=>i!==index&&pathKey(v)===pathKey(path)))return pathIssue('This folder is already listed.');
        if(!roots&&!pathDraft.characterRoots.some(v=>pathKey(v)===parentKey(path)))
            return pathIssue('Choose a character folder directly inside one of the listed locations.');
        if((roots?pathDraft.excludedFolders:pathDraft.characterRoots).some(v=>pathKey(v)===pathKey(path)))
            return pathIssue('This path is already in the other list.')
    }
    const old=list[index];
    if(path)list[index]=path;
    else list.splice(index,1);
    if(roots&&old&&pathKey(old)!==pathKey(path||'')){
        pathDraft.excludedFolders=pathDraft.excludedFolders.filter(p=>parentKey(p)!==pathKey(old))
    }
    paintLocations()
}
function foldersChanged(next){
    return D.settings.firstRun||D.settings.invalid||['characterRoots','excludedFolders'].some(k=>JSON.stringify(D.settings[k])!==JSON.stringify(next[k]))
}
function optionsChanged(){
    return foldersChanged(pathDraft)||selectedDevice()!==defaultDevice()
}
async function saveSettings(b,skip=false){
    const first=D.settings.firstRun,device=selectedDevice(),previous=defaultDevice();
    // Explicitly saving the Studio tab can pin the displayed CPU after a GPU was disconnected.
    const saveDevice=first||device!==previous||(!$('#deviceDefault').closest('[hidden]')&&prefs.device!==device);
    pathIssue('');
    if(saveDevice||foldersChanged(pathDraft)||skip){
        b.disabled=true;const label=b.innerHTML;b.textContent='Checking…';busy=true;
        try{
            const next=skip?{characterRoots:[],excludedFolders:[]}:pathDraft;
            if(foldersChanged(next)){
                mirrorEpoch++;
                const r=await api('settings',next);
                D.settings=r.settings;applyMirror(r.drive);
                if(form?.engine==='Base')form.who=person(chosen()?.who)?.key||''
            }
            if(saveDevice){
                await api('state',{...prefs,device});
                prefs.device=device;
                for(const draft of [...Object.values(sessions),...Object.values(memo)]){
                    if(draft&&recordingDevice(draft.device||previous)===previous)draft.device=device
                }
                if(isWriter()&&previous!==device)form.device=device;
                if(!first&&Object.keys(memo).length)await api('workspace',memo)
            }
        }catch(e){pathIssue(e.message);return false}
        finally{busy=false;b.disabled=false;b.innerHTML=label}
    }
    close();
    if(screen==='exports'&&listFilter&&!person(listFilter))listFilter='';
    if(isWriter())renderWriter();else if(screen!=='import')renderList();
    toast(first?'Studio is ready.':'Settings saved.');
    return true
}
function openRoots(){
    const items=D.drive.locations;
    if(!items.length)return settings();
    if(items.length===1&&items[0].connected)return api('folder',{place:'root',index:0});
    modal('Open a location',`<div class="group">${items.map((d,i)=>`<button class="locationRow flex" data-act="openLocation" data-key="${i}" ${d.connected?'':'disabled'}>
        <span class="locIcon">${icon('folder')}</span>
        <span class="fill"><b class="break">${esc(leaf(d.path))}</b><small class="break">${esc(d.path)}</small></span>
        <small>${d.connected?plural(d.count,'character'):'Offline'}</small></button>`).join('')}</div>`)
}
async function settingsAction(a,k,b){
    switch(a){
    case 'settings':return settings();
    case 'settingsTab':return settingsTab(k);
    case 'openRoots':return openRoots();
    case 'manageDownloads':
        if(optionsChanged())return pathIssue('Save your settings before opening downloads.');
        if(await ask('Restart Studio to manage downloads?','Your current script will be saved. You can check local files first and decide whether to download anything.','Restart Studio')!=='yes')return;
        return window.requestClose(true);
    case 'openLocation':{
        if(!$('#settingsIssue'))close();
        return api('folder',{place:'root',index:+k})
    }
    case 'removePath':return revisePath(k,+b.dataset.index,null);
    case 'pickLocation':{
        const idx=b.dataset.index===undefined?pathDraft[k].length:+b.dataset.index;
        const excluded=k==='excludedFolders';
        const start=pathDraft[k][idx]||(excluded?pathDraft.characterRoots.at(-1):'')||'';
        const path=await api('pickRoot',{excluded},start);
        if(path)revisePath(k,idx,path);
        return
    }
    case 'skipSetup':return saveSettings(b,true);
    case 'saveSettings':return saveSettings(b)
    }
}
