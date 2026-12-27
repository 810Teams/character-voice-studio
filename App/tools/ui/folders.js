'use strict';
// null shows everything. The empty string means files directly inside Voice.
let folderFilter=null,folderEdit=null;
const folderOps=['pickExportView','newExportFolder','renameExportFolder','deleteExportFolder','openExportFolder','moveExports','saveFolder'];
const folderLabel=name=>name||'Voice (top level)';
const folderNames=people=>[...new Set(people.flatMap(c=>c.subfolders||[]))].sort(alphabetical.compare);
const shownPeople=()=>D.cast.filter(c=>!listFilter||listFilter===c.key);
const ownsFolder=(person,name)=>!name||person.subfolders?.includes(name);
function validateFolderFilter(){
    if(listFilter&&!person(listFilter))listFilter='';
    if(!D.cast.length||folderFilter&&!shownPeople().some(c=>ownsFolder(c,folderFilter)))folderFilter=null
}
function drawFolderPane(){
    const pane=$('#folderPane');
    if(!pane)return;
    const people=shownPeople(),names=folderNames(people);
    const counts=new Map([[null,0],['',0]]);
    for(const t of D.drive.tracks){
        if(listFilter&&listFilter!==t.who)continue;
        counts.set(null,counts.get(null)+1);
        counts.set(t.collection,(counts.get(t.collection)||0)+1)
    }
    const online=people.filter(c=>c.connected);
    const combined=!listFilter&&names.length<people.reduce((n,c)=>n+(c.subfolders?.length||0),0);
    const render=name=>{
        const all=name===null,active=name===folderFilter;
        const label=all?'All exports':folderLabel(name);
        const k=keyAttr(all?'/':name);
        const edits=name&&online.some(p=>ownsFolder(p,name))?
            ib('renameExportFolder','edit','Rename folder '+name,k)+ib('deleteExportFolder','trash','Delete folder '+name,k):'';
        return `<div class="folderRow${active?' current':''}">
            <button class="folderLink" data-act="pickExportView" ${k} title="${esc(label)}" aria-pressed="${active}">
                ${icon(all?'library':'folder',17)}<span class="ellipsis">${esc(label)}</span><span class="folderCount">${counts.get(name)||0}</span>
            </button>${edits}</div>`
    };
    const scroll=$('#folderList')?.scrollTop||0;
    pane.innerHTML=`<div class="folderHeader spread"><h2>Folders</h2>
        ${btn('newExportFolder','New folder','solid slim','plus','',online.length?'':'disabled')}</div>
        <div id="folderList">${render(null)}${render('')}<div class="folderChildren">${names.map(render).join('')}</div>
        ${!names.length?'<p class="small">No subfolders yet.</p>':''}</div>
        ${!online.length?'<p class="small warn">Offline · Read only</p>':combined?
            '<p class="folderNote small">Matching folder names appear together. Choose a character above to see their folders.</p>':''}`;
    $('#folderList').scrollTop=scroll;
    $('#folderList .current')?.scrollIntoView({block:'nearest'})
}
function emptyExportFolder(){
    return `<div class="empty"><span class="sigil">${icon('folder',30)}</span><h3>${folderFilter?'This folder is empty':'No files directly in Voice'}</h3>
        <p>Choose recordings in All exports and use Move to… to put them here.</p>
        ${btn('pickExportView','All exports','btn slim','library','',keyAttr('/'))}</div>`
}
function pickExportView(name){
    folderFilter=name==='/'?null:name;
    selectedIds.clear();anchorId='';pageNum=0;listQuery='';
    if($('#listSearch'))$('#listSearch').value='';
    drawFolderPane();renderRows()
}
const folderPerson=c=>`<div class="flex folderOwner">${avatar(c)}<div class="fill"><b class="break">${esc(c.name)}</b><small class="break">${esc(c.location||c.jp||'')}</small></div></div>`;
function folderOwners(people){
    if(people.length===1)return folderPerson(people[0]);
    return `<div><label for="folderWho">Character</label><select id="folderWho">
        <option value="">Choose a character…</option>${people.map(c=>option(c.key,[c.name,c.jp,c.location].filter(Boolean).join(' · '),'')).join('')}</select></div>`
}
function nameField(name=''){
    return `<div id="folderNameBox"><label for="folderName">Folder name</label>
        <input id="folderName" maxlength="255" autocomplete="off" spellcheck="false" placeholder="e.g. 02 - Morning" value="${esc(name)}">
        <small>Start with a letter or number. A number at the start sets the order.</small></div>`
}
function destinationField(people,source,canCreate){
    const names=['',...folderNames(people)].filter(name=>name!==source);
    return `<div><label for="folderTo">${canCreate?'Destination':'Keep recordings in'}</label><select id="folderTo">
        ${names.map(name=>option(name,folderLabel(name))).join('')}
        ${canCreate?'<option value="/">＋ New folder…</option>':''}</select></div>${canCreate?nameField():''}`
}
function currentOwner(){
    const key=$('#folderWho')?.value||'';
    return folderEdit.people.length===1?folderEdit.people[0]:byKey(folderEdit.people,key)
}
function updateFolderForm(){
    const {action,name,people}=folderEdit;
    const owner=currentOwner();
    const fields=$('#folderDetails');
    const submit=$('[data-act="saveFolder"]');
    if(action==='delete'){
        const count=owner?D.drive.tracks.filter(t=>t.who===owner.key&&t.collection===name).length:0;
        fields.innerHTML=!owner?'':count?`<p>Choose where to keep ${count===1?'this recording':'these '+count+' recordings'}.</p>${destinationField([owner],name,false)}`:
            '<p>Studio will remove this folder only if it’s empty.</p>'
    }
    const to=$('#folderTo');
    if(action==='move'){
        const create=to.value==='/';
        $('#folderNameBox').hidden=!create;
        const missing=people.filter(c=>!ownsFolder(c,to.value)).length;
        fields.textContent=missing&&!create?'Studio will create this folder for '+plural(missing,'character')+'.':'';
        fields.hidden=!fields.textContent
    }
    submit.disabled=action!=='move'&&!owner
}
function openFolderForm(action,name='',rows=[]){
    const moving=action==='move';
    const people=moving?[...new Set(rows.map(r=>person(r.who)))]:shownPeople().filter(c=>c.connected&&ownsFolder(c,name));
    if(!people.length||people.some(c=>!c?.connected))throw Error('Refresh Exports and choose a connected character.');
    if(action==='open'&&people.length===1)return revealExportFolder(people[0],name);
    folderEdit={action,name,people,rows};
    const heading={create:'New folder',rename:'Rename folder',delete:'Delete folder',open:'Open folder',move:'Move '+plural(rows.length,'recording')};
    const button={create:'Create folder',rename:'Rename',delete:'Delete folder',open:'Open folder',move:'Move'};
    const from=moving?[...new Set(rows.map(r=>r.t.collection))]:[];
    const intro=moving&&people.length>1?`<p>${plural(people.length,'character')} selected. Each file stays with its own character.</p>`:folderOwners(people);
    const child=moving&&from.length===1?from[0]:name;
    const source=child||action==='delete'||moving?`<p class="small folderPath break">${icon('folder',16)} ${moving&&from.length>1?'Multiple folders':esc(['Voice',child].filter(Boolean).join(' / '))}</p>`:'';
    modal(heading[action],`<div class="folderForm group">${intro}${source}
        ${action==='create'||action==='rename'?nameField(name):moving?destinationField(people,from.length===1?from[0]:null,true):''}
        <div id="folderDetails" class="group small" aria-live="polite"></div>
        <div class="foot">${btn('close','Cancel','btn')}${btn('saveFolder',button[action],action==='delete'?'deleteBtn':'primary',action==='delete'?'trash':'folder')}</div></div>`);
    if($('#folderWho'))$('#folderWho').onchange=updateFolderForm;
    if($('#folderTo'))$('#folderTo').onchange=()=>{
        updateFolderForm();if($('#folderTo').value==='/')$('#folderName').focus()
    };
    updateFolderForm();portraits();
    const input=$('#folderName');
    if(input)input.onkeydown=e=>{
        if(e.key==='Enter'&&!e.isComposing){e.preventDefault();$('[data-act="saveFolder"]').click()}
    };
    if($('#folderWho'))$('#folderWho').focus();
    else if(input&&!$('#folderNameBox').hidden){input.focus();input.select()}
    else $('#folderTo')?.focus()
}
function revealExportFolder(c,name){
    return api('folder',{who:c.key,subfolder:name,revision:c.folderRevision})
}
function moveNotice(plan,request,people){
    const {action,folder,to}=request;
    const notes=[];
    if(people.length===1)notes.push(characterName(people[0].key));
    else notes.push(`Each recording stays with its character across ${people.length} character folders.`);
    if(action==='rename'){
        notes.push(`“${folder}” → “${request.name}”`);
        if(plan.other)notes.push(plural(plan.other,'other item')+' will stay inside the renamed folder.')
    }else{
        if(plan.count)notes.push(`Move ${plural(plan.count,'recording')} to ${to?'Voice / '+to:'Voice (top level)'}.`);
        if(plan.count&&!to)notes.push('Apps that require a subfolder may skip files saved directly in Voice.');
        if(plan.created)notes.push(`Create ${plural(plan.created,'folder')}.`);
        if(plan.skipped)notes.push(`${plural(plan.skipped,'recording')} already in the destination will stay in place.`);
        if(plan.collisions)notes.push(`${plural(plan.collisions,'filename')} will get a suffix to keep both copies.\n`+
            plan.examples.map(x=>x.before+' → '+x.after).join('\n'));
        if(action==='delete')notes.push(`Remove “${folder}” only when it is empty. No recordings will be deleted.`)
    }
    notes.push('If these folders sync, the changes sync too.');
    return notes.join('\n\n')
}
async function saveFolder(){
    const button=$('[data-act="saveFolder"]');
    if(!button||button.disabled)return;
    const edit=folderEdit,{action,name,rows}=edit;
    const people=action==='move'?edit.people:[currentOwner()];
    if(action==='open'){await revealExportFolder(people[0],name);close();return}
    const q={action,revisions:Object.fromEntries(people.map(c=>[c.key,c.folderRevision]))};
    if(action==='move'){
        q.items=rows.map(r=>r.id);
        q.allowCreate=true
    }else q.who=people[0].key;
    if(action==='rename'||action==='delete')q.folder=name;
    if(action==='create'||action==='rename'||$('#folderTo')?.value==='/'){
        q.name=$('#folderName').value.trim();
        if(!q.name){$('#folderName').focus();throw Error('Enter a folder name.')}
        if(action==='move'&&people.every(c=>ownsFolder(c,q.name))){
            $('#folderName').focus();throw Error('That folder already exists. Choose it in Destination or enter a new name.')
        }
    }
    if(action==='move'||action==='delete')q.to=$('#folderTo')?.value==='/'?q.name:$('#folderTo')?.value||'';
    stop();
    const label=button.innerHTML;
    const inputs=$$('.folderForm input,.folderForm select');
    button.disabled=true;button.textContent='Checking…';
    inputs.forEach(el=>el.disabled=true);
    try{
        const plan=await api('folderPlan',q);
        if(!button.isConnected||!$('#pop').open||folderEdit!==edit)return;
        button.innerHTML=label;
        const title={rename:'Rename folder?',delete:'Delete folder?',move:'Move recordings?'};
        if(action!=='create'&&await ask(title[action],moveNotice(plan,q,people),
            action==='delete'?(plan.count?'Move and delete folder':'Delete folder'):action==='move'?'Move':'Rename',
            'Cancel','',action==='delete')!=='yes')return;
        const pending={create:'Creating folder',rename:'Renaming folder',move:'Moving recordings',delete:'Removing folder'};
        ++mirrorEpoch;
        const result=await run(pending[action],'Verifying files and folders',()=>api('folderConfirm',{token:plan.token}));
        applyMirror(result.drive);
        selectedIds.clear();anchorId='';pageNum=0;listQuery='';
        if(people.length===1)listFilter=people[0].key;
        folderFilter=action==='delete'&&!result.count?null:q.to??q.name;
        renderList();
        const status={create:'Folder created.',rename:'Folder renamed.',delete:'Folder deleted.',move:''};
        const moved=result.count?'Moved '+plural(result.count,'recording')+'.':'';
        toast([moved,status[action]].filter(Boolean).join(' '))
    }finally{
        if(button.isConnected){
            button.disabled=false;button.innerHTML=label;
            inputs.forEach(el=>el.disabled=false)
        }
    }
}
function folderAction(action,key){
    switch(action){
    case 'pickExportView':return pickExportView(key);
    case 'newExportFolder':return openFolderForm('create');
    case 'renameExportFolder':return openFolderForm('rename',key);
    case 'deleteExportFolder':return openFolderForm('delete',key);
    case 'openExportFolder':return !listFilter&&folderFilter===null?openRoots():openFolderForm('open',folderFilter||'');
    case 'moveExports':return openFolderForm('move','',key?[rowById(key)]:results.filter(r=>selectedIds.has(r.id)));
    case 'saveFolder':return saveFolder()
    }
}
