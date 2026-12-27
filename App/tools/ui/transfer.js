'use strict';
const transferOps=['exportWork','inspectWork','importWork','cancelWork'];
let workPreview;
function transferPane(){
    const recordings=docs.reduce((n,d)=>n+(d.clips?.length||0),0);
    const drafts=docs.filter(d=>d.kind==='draft').length+Object.keys(memo).length;
    const hasWork=!!(clones.length||docs.length||drafts||(isWriter()&&dirty));
    const totals=[plural(clones.length,'sample'),plural(recordings,'recording'),plural(drafts,'draft')].join(' · ');
    return `<div><h3>Back up or move your work</h3><p class="small">Transfer samples, transcripts, recordings, generation settings and drafts in one private ZIP file.</p></div>
        <div class="flex transferCard"><span class="locIcon">${icon('download',20)}</span>
            <div class="fill"><b>Export work</b><p class="small">${hasWork?totals:'Your local library is empty.'}</p></div>
            ${btn('exportWork','Export ZIP','solid','download','',hasWork?'':'disabled')}</div>
        <div class="flex transferCard"><span class="locIcon">${icon('upload',20)}</span>
            <div class="fill"><b>Import work</b><p class="small">Preview a backup before adding items. Existing work stays in place.</p></div>
            ${btn('inspectWork','Choose ZIP','btn','upload')}</div>
        <small>The ZIP leaves out models, preferences, Trash and files in character folders. Copy those folders separately if you need your exports on another PC.</small>`
}
function releaseTransfer(){
    const plan=workPreview;workPreview=null;
    if(plan)api('dropWork',{token:plan.token}).catch(error)
}
function workSummary(counts){
    return `<div class="transferSummary">${[['samples','Samples'],['recordings','Recordings'],['drafts','Drafts']].map(([k,name])=>
        `<div class="spread"><span>${name}</span><b>${counts[k]}</b></div>`).join('')}</div>`
}
function workDetails(result){
    return `${result.skipped?`<p class="small">${plural(result.skipped,'item')} skipped. Studio keeps your existing copies.</p>`:''}
    ${result.conflicts?.length?`<details class="details"><summary>Skipped items with changes</summary><p class="warn break copy">${esc(result.conflicts.join('\n'))}</p></details>`:''}
    ${result.unmatched?`<p class="small">${plural(result.unmatched,'character link')} could not be matched. You can pair samples in the editor.</p>`:''}
    ${result.working?'<p class="small">Unfinished scripts will appear as saved drafts. Your current script stays open.</p>':''}`
}
async function transferAction(a,b){
    if(a==='cancelWork'){close();settings(false,'transfer');return}
    if(a==='importWork'){
        const token=workPreview.token;workPreview=null;
        const r=await run('Importing work','Adding new items',()=>api('importWork',{token}));
        updateData(r.library);prefs=D.state=r.state;
        if(isWriter())renderWriter();else if(screen!=='import')renderList();
        modal('Import complete',`${workSummary(r.counts)}${workDetails(r)}<div class="foot">${btn('close','Done','primary','check')}</div>`);
        return
    }
    if(optionsChanged()){
        if(await ask('Save settings first?','Studio uses your saved locations to match characters.','Save and continue')!=='yes')return;
        if(!await saveSettings(b))return
    }
    if(isWriter())await remember();
    const writing=a==='exportWork';
    const name='Voice Studio '+new Date().toISOString().slice(0,19).replace('T',' ').replaceAll(':','-')+'.zip';
    try{
        const result=await run(writing?'Exporting work':'Checking backup',writing?'Choose where to save your ZIP file':'Choose a Voice Studio ZIP file',()=>api(a,{},writing?name:''));
        if(!result){settings(false,'transfer');return}
        if(writing){
            modal('Work exported',`<p class="break copy">${esc(result.path)}</p>${workSummary(result.counts)}
                <small>Keep this ZIP private. It contains your audio and dialogue.</small><div class="foot">${btn('close','Done','primary','check')}</div>`);
            return
        }
        workPreview=result;
        const any=Object.values(result.counts).some(Boolean);
        modal('Preview import',`<b class="break">${esc(result.name)}</b><p>${any?'These items will be added to this installation.':'There are no new items to add.'}</p>
            ${workSummary(result.counts)}${workDetails(result)}
            <div class="foot">${btn('cancelWork',any?'Cancel':'Back','btn')}${any?btn('importWork','Import work','primary','upload'):''}</div>`)
    }catch(e){settings(false,'transfer');throw e}
}
