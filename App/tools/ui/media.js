'use strict';
let listQuery='',listFilter='',sortBy='recent',pageNum=0,results=[],allRows=[],anchorId='',activeEdit='';
const selectedIds=new Set(),pageSize=50;
const pageLabels={samples:'Samples',recordings:'Recordings',exports:'Exports',trash:'Trash',drafts:'Drafts'};
const dataKind={samples:'sample',recordings:'recording',exports:'drive',drafts:'draft'};
const orderByPage={exports:'character'};
const alphabetical=new Intl.Collator(undefined,{numeric:true});
function resetList(){
    listQuery='';listFilter='';folderFilter=null;sortBy=orderByPage[screen]||'recent';pageNum=0;selectedIds.clear();anchorId=''
}
function buildEntries(){
    if(screen==='samples')return clones.map(v=>({id:v.key,name:v.name,kind:v.kind,who:v.who,sec:v.seconds,
        meta:kindName(v),sub:v.voiceText||'Audio only',v,play:{kind:'clone',voice:v.key},item:{key:v.key}}));
    if(screen==='recordings')return docs.filter(d=>d.job).flatMap(d=>d.clips.map(r=>({
        id:d.job+'-'+r.index,name:clipTitle(d.job,r),sub:r.text,who:d.engine==='Base'?d.who:'',sec:r.seconds,
        meta:voiceName(d),date:d.date,d,r,play:{kind:'take',job:d.job,i:r.index},item:{job:d.job,i:r.index}})));
    if(screen==='exports')return D.drive.tracks.map(t=>({id:t.id,name:t.title,sub:[t.collection||'Voice',t.text||t.file].filter(Boolean).join(' · '),who:t.who,sec:t.seconds,meta:characterName(t.who),
        t,play:t.available?{kind:'drive',id:t.id}:null,item:{id:t.id}}));
    if(screen==='drafts')return [
        ...Object.entries(memo).map(([key,o])=>({id:key,name:o.title||o.lines?.slice(0,45)||'Untitled',sub:o.lines,who:o.who,meta:'Working draft',o})),
        ...docs.filter(d=>d.kind==='draft').map(d=>({id:d.id,name:d.name,sub:d.text,who:d.who,meta:'Saved draft',date:d.date,d,item:{id:d.id}}))];
    if(screen==='trash')return D.mediaTrash.map(t=>({id:t.id,name:t.name,sub:[t.collection,t.filename].filter(Boolean).join(' / ')||new Date(t.deleted).toLocaleString(),
        meta:({recording:plural(t.clips.length,'recording'),sample:'Sample',drive:'Character export',draft:'Draft',working:'Working draft'})[t.kind],
        who:t.who,t,play:t.clips[0]?.playable?{kind:'deleted',id:t.id,i:0}:null}));
    return []
}
function pageActions(){
    if(screen==='samples'&&!allRows.length)return '';
    if(screen==='samples')return btn('design','Design voice','btn','design')+btn('choose','Import audio','primary','upload','Select one or more files');
    if(screen==='recordings')return btn('nav','Drafts','btn','file','',keyAttr('drafts'))+btn('nav','New recording','primary','plus','',keyAttr('record'));
    if(screen==='exports')return btn('openExportFolder',D.drive.locations.length?'Open folder':'Add location','btn','folder')+btn('rescan','Refresh','btn','refresh');
    if(screen==='drafts')return btn('nav','Recordings','btn','back','',keyAttr('recordings'))+btn('open','Open draft','btn','folder');
    return btn('nav','Recordings','btn','back','',keyAttr('recordings'))
}
function renderList(){
    allRows=buildEntries();
    const messages={
        samples:allRows.length?'Import audio, or select multiple samples to combine them.':'Create your first reusable voice.',
        recordings:'Open a recording to review it, save an MP3 or export it to a character.',
        exports:mirrorSummary(),trash:'Restore deleted items or permanently remove them from this PC.',
        drafts:'Continue a script or open a saved draft.'};
    const label=pageLabels[screen];
    const folders=screen==='exports'&&D.cast.length>0;
    if(screen==='exports')validateFolderFilter();
    const toolbar=allRows.length||folders?`<div class="toolbar flex wrap">
        ${folders?`<select id="whoFilter" class="filterWho" aria-label="Character">${whoOptions(listFilter,'All characters')}</select>`:''}
        <div class="search">${icon('search')}<input id="listSearch" type="search" autocomplete="off" value="${esc(listQuery)}" aria-label="Search ${label}" placeholder="${screen==='samples'?'Search names, characters or transcripts':screen==='exports'?'Search characters, folders or dialogue':'Search '+label.toLowerCase()}"></div>
        ${screen==='samples'?segment('filterType',[['','All'],['designed','Designed'],['cloned','Cloned']],listFilter):''}
        ${!['trash','drafts'].includes(screen)?`<select id="sort" aria-label="Sort list" class="compactSelect">${screen==='exports'?'':option('recent','Newest first',sortBy)}${option('name','Name A–Z',sortBy)}${option('character','Character name A–Z',sortBy)}${option('length','Longest first',sortBy)}</select>`:''}</div>`:'';
    const list=`<div id="listArea"><div id="selection"></div><div id="rows"></div><div id="pager"></div></div>`;
    $('#main').innerHTML=`<div class="page catalog${folders?' withFolders':''}"><div class="pagehead spread wrap"><div><h1>${label}${allRows.length?`<span class="itemCount">${allRows.length}</span>`:''}</h1><p ${screen==='exports'?'id="mirrorSummary"':''}>${esc(messages[screen])}</p></div><div class="row">${pageActions()}</div></div>
    ${D.issues.length?`<p class="warn">Some local files need attention. See Settings for details.</p>`:''}
    ${toolbar}${folders?`<div class="exportLayout"><aside id="folderPane" aria-label="Export folders"></aside>${list}</div>`:list}</div>`;
    if(folders)drawFolderPane();
    if($('#listSearch'))$('#listSearch').oninput=e=>{listQuery=e.target.value;filterChanged()};
    if($('#whoFilter'))$('#whoFilter').onchange=e=>{listFilter=e.target.value;folderFilter=null;drawFolderPane();filterChanged()};
    if($('#sort'))$('#sort').onchange=e=>{sortBy=orderByPage[screen]=e.target.value;pageNum=0;anchorId='';renderRows()};
    renderRows()
}
function filterChanged(){
    pageNum=0;selectedIds.clear();anchorId='';
    $$('[data-act="filterType"]').forEach(b=>{const on=b.dataset.key===listFilter;b.classList.toggle('on',on);b.setAttribute('aria-pressed',on)});
    renderRows()
}
function emptyList(){
    if(screen==='exports'&&D.cast.length&&folderFilter!==null&&!listQuery)return emptyExportFolder();
    if(allRows.length||screen==='exports'&&listQuery)return `<div class="empty"><h3>No matches</h3>${btn('clearSearch','Clear filters','btn slim','refresh')}</div>`;
    if(screen==='samples')return `<div class="firstUse">
        <button data-act="choose" class="firstCard accentCard"><span class="sigil">${icon('upload',30)}</span>
            <h2>Clone from audio</h2><p>Import one clip or combine several from the same speaker. You can also drop files here.</p>
            <span class="primary demo">Import audio</span></button>
        <button data-act="design" class="firstCard"><span class="sigil mint">${icon('design',30)}</span>
            <h2>Design a voice</h2><p>Describe the sound you want, try a line and keep the reading you like.</p>
            <span class="btn demo">Design voice</span></button>
        </div><p class="localHint">${icon('folder',16)} Samples stay on this PC. Choose a character later, if you like.</p>`;
    const content={recordings:['mic','No recordings yet','When you generate a line, it appears here.','record','Record a line'],
        drafts:['file','No drafts yet','Your saved and unfinished scripts will appear here.','record','Write a line'],
        exports:['export','No character exports yet','This list shows files in character folders. To save an MP3 anywhere else, open a recording and choose Save MP3.','recordings','Open Recordings'],
        trash:['trash','Trash is empty','Deleted items will appear here until you remove them permanently.']}[screen];
    return `<div class="empty"><span class="sigil">${icon(content[0],27)}</span><h2>${content[1]}</h2><p>${content[2]}</p>
        ${content[3]?btn(content[3]==='settings'?'settings':'nav',content[4],'btn','','',keyAttr(content[3])):''}</div>`
}
function orderRows(rows,by,page){
    if(by==='name')rows.sort((a,b)=>alphabetical.compare(a.name,b.name));
    if(by==='character'){
        // Use current display names, then offline links, then unassigned items.
        const people=[...D.cast].sort((a,b)=>alphabetical.compare(a.name,b.name));
        const ranks=new Map(people.map((p,i)=>[p.key,i]));
        const rank=r=>ranks.get(r.who)??(r.who?people.length:people.length+1);
        rows.sort((a,b)=>rank(a)-rank(b)||(page==='exports'?
            alphabetical.compare(a.t.collection,b.t.collection)||alphabetical.compare(a.t.file,b.t.file):alphabetical.compare(a.name,b.name)))
    }
    if(by==='length')rows.sort((a,b)=>(b.sec??b.seconds??0)-(a.sec??a.seconds??0));
    return rows
}
function renderRows(reveal=''){
    if(!$('#rows'))return;
    stop();allRows=buildEntries();
    const query=fold(listQuery);
    results=allRows.filter(r=>(!listFilter||listFilter===(screen==='samples'?r.kind:r.who))&&
        (screen!=='exports'||folderFilter===null||r.t.collection===folderFilter)&&
        (!query||fold([r.name,r.sub,r.meta,r.date,characterName(r.who),person(r.who)?.jp,r.t?.file].join(' ')).includes(query)));
    const available=new Set(results.filter(canSelectRow).map(r=>r.id));selectedIds.forEach(id=>{if(!available.has(id))selectedIds.delete(id)});
    orderRows(results,sortBy,screen);
    const previousPage=pageNum,scroll=$('#rows').scrollTop;
    const index=reveal?results.findIndex(r=>r.id===reveal):-1;
    if(index>=0)pageNum=Math.floor(index/pageSize);
    pageNum=Math.max(0,Math.min(Math.ceil(results.length/pageSize)-1,pageNum));
    const first=pageNum*pageSize,visible=results.slice(first,first+pageSize);
    $('#rows').innerHTML=visible.length?visible.map(rowHtml).join(''):emptyList();
    $('#rows').scrollTop=reveal&&previousPage===pageNum?scroll:0;
    $('#pager').innerHTML=results.length>pageSize?`<div class="row"><small>${first+1}–${first+visible.length} of ${results.length}</small>
        ${btn('prev','Previous','btn slim','','',pageNum?'':'disabled')}${btn('next','Next','btn slim','','',first+pageSize<results.length?'':'disabled')}</div>`:'';
    refreshSelection();portraits();
    if(index>=0){
        const row=$('#rows').children[index-first];
        row.scrollIntoView({block:'nearest'});
        row.querySelector('[data-act="view"]').focus({preventScroll:true})
    }
}
const canSelectRow=r=>screen!=='exports'||!!r.t.connected;
const selectable=()=>['samples','recordings','exports','trash'].includes(screen)&&(screen!=='exports'||D.drive.state==='ready');
function rowHtml(r){
    const k=keyAttr(r.id),checked=selectedIds.has(r.id);
    const itemTitle=screen==='samples'?'Edit sample':screen==='exports'?'View export':screen==='recordings'?'Review recording':'Open';
    const remove=ib('remove','trash','Delete '+r.name,k),edit=ib('rename','edit','Rename '+r.name,k);
    const c=person(r.who);
    let controls='',meta='';
    switch(screen){
    case 'samples':
        controls=btn('use','Use','solid slim','mic','Record with '+r.name,k)+ib('editSample','edit','Edit or link '+r.name,k)+remove;
        meta=`<span class="kind ${r.kind}">${r.meta}</span><span class="paired">${c?avatar(c)+`<span class="ellipsis">${esc(c.name)}</span>`:r.who?'Offline':'Unassigned'}</span>`;break;
    case 'recordings':{
        controls=btn('view','Review','btn slim','','',k)+edit+remove;
        const label=c?.name||(r.who?'Offline':'Unassigned');
        meta=sortBy==='character'
            ?`<div class="paired" title="${esc(label+' · '+r.meta+' · '+r.date)}">${c?avatar(c):''}<div class="fill"><span class="ellipsis">${esc(label)}</span><small class="ellipsis">${esc(r.meta)}</small></div></div>`
            :`<div class="fill"><span class="ellipsis">${esc(r.meta)}</span><small class="ellipsis">${esc(r.date)}</small></div>`;
        break;
    }
    case 'exports':
        controls=btn('view','Open','btn slim','','',k)+(canSelectRow(r)?edit+remove:'');
        meta=`<span class="paired">${avatar(c)}<span class="ellipsis" title="${esc(r.meta)}">${esc(c?.name)}${r.t.connected?'':' · Offline'}</span></span>`;break;
    case 'drafts':
        controls=btn('view','Continue','btn slim','','',k)+remove;meta=`<span>${esc(r.meta)}<small>${esc(r.date)}</small></span>`;break;
    case 'trash':
        controls=btn('restore','Restore','btn slim','refresh','',k)+ib('purge','trash','Delete permanently',k);meta=`<span>${esc(r.meta)}</span>`;break
    }
    return `<div class="assetRow ${checked?'isChecked':''}" data-row="${esc(r.id)}">
        ${selectable()?`<input type="checkbox" class="checkRow" ${canSelectRow(r)?'':'disabled'} ${checked?'checked':''} ${k} aria-label="Select ${esc(r.name)}">`:''}
            ${r.play?playBtn(r.play,r.name,true):`<span class="placeholder">${icon(screen==='drafts'?'file':screen==='trash'?'archive':'export')}</span>`}
        <button class="name fill" data-act="view" ${k} title="${esc(itemTitle+' · '+r.name)}"><b class="ellipsis">${esc(r.name)}</b><small class="ellipsis">${esc(r.sub)}</small></button>
        <div class="rowMeta ${screen}">${meta}</div><span class="seconds">${r.sec?dur(r.sec):''}</span>
        <div class="controls">${controls}</div></div>`
}
function selectionActions(n,total){
    const all=n<total?btn('all','Select all '+total,'ghost slim'):'';
    const clear=btn('none','Clear','ghost slim');
    const review=screen==='samples'&&n>1?btn('reviewSelected','Review','btn slim','edit','Review selected samples in list order'):'';
    const manage=screen==='samples'?review+(n>1?btn('combineSelected','Combine','solid slim','wave','Combine selected clips into one new sample'):'')+transcribeButton():screen==='trash'?btn('restoreSelected','Restore','btn slim','refresh'):'';
    const remove=screen==='trash'?btn('purgeSelected','Delete permanently','deleteBtn slim','trash')
        :btn('deleteSelected',screen==='exports'?'Delete exports':'Delete selected','deleteBtn slim','trash');
    const move=screen==='exports'?btn('moveExports','Move to…','solid slim','folder'):'';
    return `<div class="row">${all}${clear}${manage}${move}${remove}</div>`
}
function refreshSelection(){
    const n=selectedIds.size,total=results.filter(canSelectRow).length;
    $('#selection').innerHTML=total&&selectable()?`
    <div class="selectbar ${n?'marked':''}"><label class="flex"><input id="selectAll" type="checkbox" ${n===total?'checked':''}>
    ${n?n+' selected':'Select all'} <span class="muted">${n?'':'· '+total}</span></label>
    ${n?selectionActions(n,total):
    `<small class="ellipsis">${screen==='exports'?esc(folderFilter===null?'All exports':folderLabel(folderFilter)):'On this PC'}</small>`}</div>`:'';
    if($('#selectAll'))$('#selectAll').indeterminate=n>0&&n!==total;
    $$('.checkRow').forEach(b=>{b.checked=selectedIds.has(b.dataset.key);b.closest('.assetRow').classList.toggle('isChecked',b.checked)})
}
function selectAll(match){
    selectedIds.clear();anchorId='';
    if(match)results.filter(canSelectRow).forEach(r=>selectedIds.add(r.id));
    refreshSelection()
}
document.addEventListener('click',e=>{
    const b=e.target;
    if(b.id==='selectAll')selectAll(b.checked);
    if(!b.classList.contains('checkRow'))return;
    const k=b.dataset.key,i=results.findIndex(x=>x.id===k),j=e.shiftKey?results.findIndex(x=>x.id===anchorId):-1;
    const rows=j<0?[results[i]]:results.slice(Math.min(i,j),Math.max(i,j)+1);
    for(const r of rows.filter(canSelectRow)){if(b.checked)selectedIds.add(r.id);else selectedIds.delete(r.id)}
    anchorId=k;refreshSelection()
});
function listKey(e){
    if(!$('#rows')||!selectable())return;
    if(e.ctrlKey&&e.key.toLowerCase()==='a'){e.preventDefault();selectAll(true)}
    if(e.key==='Escape')selectAll(false);
    if(e.key==='Delete'&&screen!=='trash'&&selectedIds.size){e.preventDefault();deleteRows(results.filter(r=>selectedIds.has(r.id))).catch(error)}
}
function rowById(id){
    const r=allRows.find(r=>r.id===id);
    if(!r)throw Error('This list changed. Choose the item again.');
    return r
}
async function viewRow(r){
    if(screen==='samples')return editSample(r.id);
    if(screen==='recordings'){
        const t=await api('inspectTake',{job:r.d.job});
        const i=t.tracks.findIndex(t=>t.index===r.r.index);
        if(i<0)throw Error('That recording has moved.');
        showTake(t,i);return
    }
    if(screen==='drafts')return loadForm(r.o?{options:r.o}:await api('load',{id:r.id}));
    if(screen==='exports')return viewExport(r.t);
    if(screen==='trash'){
        modal(r.name,`<p>${esc(r.meta)} · ${esc(r.sub)}</p>
        ${r.t.root?`<p class="small copy">${esc(r.t.root)}</p>`:''}
        ${r.t.clips.map((c,i)=>`<div class="flex">${c.playable?playBtn({kind:'deleted',id:r.id,i},c.title,true):''}<div class="fill ellipsis">${esc(c.title)}</div><span class="seconds">${c.seconds?dur(c.seconds):''}</span></div>`).join('')}
        <div class="foot">${btn('purge','Delete permanently','danger','trash','',keyAttr(r.id))}${btn('restore','Restore','primary','refresh','',keyAttr(r.id))}</div>`)
    }
}
async function changeMedia(q,title,detail,yes){
    stop();
    const batch=q.items?.length>15;
    const plan=await (batch?run('Checking selection','Checking files before deletion',()=>api('mediaPlan',q)):api('mediaPlan',q));
    if(plan.renamedFolders?.length)detail+='\n\nThe original folder was renamed. Restore to '+plan.renamedFolders.map(name=>'“'+name+'”').join(', ')+'.';
    if(plan.restoreToVoice)detail+='\n\nThe original folder is unavailable for '+plural(plan.restoreToVoice,'file')+'. These files will go directly in Voice. Existing files stay in place.';
    if(await ask(title,detail,yes,'Cancel','',q.action!=='restore'&&q.action!=='rename')!=='yes')return null;
    const r=await run(q.action==='restore'?'Restoring':q.action==='rename'?'Renaming':q.action==='purge'?'Deleting permanently':'Moving to Trash','Checking the selected files',()=>api('mediaConfirm',{token:plan.token}));
    updateData(r);if(r.drive)applyMirror(r.drive);
    memo=r.memo;
    if(r.change.workspace)delete sessions[r.change.workspace];
    if(r.failures?.length)r.change.failures=r.failures;
    selectedIds.clear();anchorId='';
    if(isWriter())renderWriter();else renderList();
    return r.change
}
async function deleteRows(rows){
    if(!rows.length)return;
    const type=rows[0].o?'working':dataKind[screen];
    const q=rows[0].o?{kind:type,id:rows[0].id}:{kind:type,items:rows.map(r=>r.item)};
    const n=rows.length,what=n===1?'“'+rows[0].name+'”':plural(n,type==='drive'?'export':type);
    const nested=type==='drive'?rows.filter(r=>r.t.collection):[];
    const scope=nested.length?'\n\n'+(n===1?[rows[0].t.collection,rows[0].t.file].join(' / '):plural(nested.length,'file')+' in voice subfolders'):'';
    const info=type==='drive'?'This removes files from the characters’ voice folders. If these folders sync, the deletion syncs too. Local recordings stay in place.'+scope:
        type==='sample'?'Recordings and source files stay in place. To record with a deleted sample again, restore it from Trash.':
        type==='recording'?'Your samples and character exports stay in place. You can recover these files from Trash.':'You can recover this draft from Trash.';
    const change=await changeMedia(q,type==='drive'?`Delete ${what} from character folders?`:`Move ${what} to Trash?`,info,type==='drive'?(n===1?'Delete export':'Delete exports'):'Move to Trash');
    if(change)toast('Moved '+plural(n,'item')+' to Trash.')
}
async function deleteTrack(keep){
    const job=take.job,i=take.tracks[track].index;
    const q={kind:'recording',job,...(keep?{keep:i}:{i})};
    const r=await changeMedia(q,keep?'Keep only this reading?':'Delete this recording?',keep?'The other readings will move to Trash.':'This local recording will move to Trash. Character exports stay in place.','Move to Trash');
    if(!r)return;
    if(docs.some(d=>d.job===job))showTake(await api('inspectTake',{job}),0);
    toast(keep?'Other readings moved to Trash.':'Recording moved to Trash.')
}
async function listAction(a,k,b){
    switch(a){
    case 'reviewSelected':return editSample(results.find(r=>selectedIds.has(r.id)).id);
    case 'filterType':listFilter=k;filterChanged();return;
    case 'clearSearch':resetList();renderList();return;
    case 'next':pageNum++;renderRows();return;
    case 'prev':pageNum--;renderRows();return;
    case 'view':return viewRow(rowById(k));
    case 'remove':return deleteRows([rowById(k)]);
    case 'all':return selectAll(true);
    case 'none':return selectAll(false);
    case 'deleteSelected':return deleteRows(results.filter(r=>selectedIds.has(r.id)));
    case 'rename':{
        const r=rowById(k);
        activeEdit=k;
        modal(screen==='exports'?'Rename export':'Rename recording',`
        <div><label for="renameInput">${screen==='exports'?'Filename':'Recording title'}</label><input id="renameInput" maxlength="${screen==='exports'?130:70}" value="${esc(screen==='exports'?r.t.file.replace(/\.[^.]*$/,''):r.name)}"></div>
        <p>${screen==='exports'?'This renames the file in the character’s voice folder.':'Your title will be used in Studio and on future exports.'}</p>
        <div class="foot">${btn('close','Cancel','btn')}${btn('saveName','Rename','primary')}</div>`);
        $('#renameInput').focus();return
    }
    case 'saveName':{
        const r=rowById(activeEdit),name=txt($('#renameInput').value);
        if(!name)throw Error('Enter a name first.');
        if(screen==='exports'){
            await changeMedia({action:'rename',kind:'drive',id:r.id,name},'Rename the export?',[r.t.collection,r.t.file].filter(Boolean).join(' / ')+' → '+name,'Rename file');
        }else{
            (prefs.titles??={})['track/'+r.d.job+'/'+r.r.index]=name;
            await setPrefs();close();renderRows()
        }
        return
    }

        case 'purgeSelected':case 'restoreSelected':{
            const restore=a==='restoreSelected',ids=[...selectedIds],subject=plural(ids.length,'item');
            const includesDrive=results.some(r=>selectedIds.has(r.id)&&r.t.kind==='drive');
            const change=await changeMedia({action:restore?'restore':'purge',ids},restore?'Restore '+subject+'?':'Delete '+subject+' permanently?',
                restore?(includesDrive?'Some exports will return to the character folders. Other items will return to the local library.':'These items will return to the local library.'):'This permanently removes the selected recovery copies from this PC. This cannot be undone.',
                restore?'Restore selected':'Delete permanently');
            if(change?.failures?.length)modal('Some items stayed in Trash',`<p>${change.count} of ${ids.length} completed.</p><p>${esc(change.failures[0])}</p><div class="foot">${btn('close','Done','btn')}</div>`);
            else if(change)toast(restore?'Restored '+subject+'.':'Deleted '+subject+' permanently.');
            return
        }
    case 'purge':case 'restore':{
        const r=rowById(k),restore=a==='restore';
        const change=await changeMedia({action:a,id:k},restore?'Restore “'+r.name+'”?':'Delete “'+r.name+'” permanently?',
            restore?(r.t.kind==='drive'?'This puts the file back in its original character folder.':'The item returns to its original location on this PC.'):'This removes the recovery copy from Trash. This cannot be undone.',
            restore?'Restore':'Delete permanently');
        if(change)toast(restore?'Restored '+r.name+'.':'Deleted permanently.');
        return
    }
    default:throw Error('Unknown action.')
    }
}
