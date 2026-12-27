let source=null,start=0,end=0,importName='',importText='',importMode='full',importLanguage='Japanese',reportTimeout,stamp='';
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
const sampleOps=['adjustParts','combineSelected','combineImport','choose','previewTrim','resetTrim','transcribe','offset','store','startBatch','transcribeSelection','startTranscription','editSample','samplePrev','sampleNext','saveNext','saveEdit','copySample','editWhisper','undoWhisper','keepWords','useWords'];
let editing=null,batch=null,editLanguage='Japanese';
function clonePage(){
    const designed=source.kind==='designed';
    $('#main').innerHTML=`<div class="page">
    <div class="pagehead spread"><div><h1>${designed?'Save designed voice':'Clone a voice'}</h1><p>Save a reusable voice on this PC.</p></div>${btn('nav','Cancel','btn','','',keyAttr('samples'))}</div>
    <div class="pagegrid">
    <section class="panel">${titlebar('Audio','wave',source.reopen?btn('adjustParts','Adjust clips','btn slim','sliders'):!designed?btn('choose','Change file','btn slim','folder'):'')}
    <div class="group">
    <div class="spread"><b class="ellipsis" title="${esc(source.name)}">${esc(source.name)}</b><span class="tag">${dur(source.seconds)}</span></div>
    <div id="trim">${wave(source.bars,0,'#8e87b4')}<div id="region" class="region"></div><div class="handle" id="left"></div><div class="handle" id="right"></div></div>
    <div class="spread wrap"><div class="row">${btn('previewTrim','Play selection','solid','play','','data-name="Sample selection"')}<b class="accent" id="length"></b></div>
    ${btn('resetTrim','Reset','slim ghost','refresh')}</div>
    <div class="cols"><div><label for="start">Start (s)</label><input id="start" type="number" min="0" step="0.01" max="${source.seconds}"></div><div><label for="end">End (s)</label><input id="end" type="number" min="0" step="0.01" max="${source.seconds}"></div></div>
    <div id="clipreport"></div>
    ${source.more||source.offset?`<details class="details"><summary>Load another section · starts at ${source.offset}s</summary><p>Read up to 30 minutes from a new starting point.</p><div class="flex"><input type="number" min="0" id="offset" value="${source.offset}">${btn('offset','Load','btn')}</div></details>`:''}
    <p class="small">Select 3 seconds to 30 minutes. Keep the full phrase and avoid overlapping voices.</p></div></section>
    <section class="panel">${titlebar('Sample','save',`<span class="tag">${kindName(source)}</span>`)}
    <div class="group"><div><label for="cloneName">Sample name</label><input id="cloneName" maxlength="64" placeholder="Give the voice a name" value="${esc(importName)}"></div>
    ${source.combined?`<p class="small">${source.combined} clips combined · Originals unchanged${source.skipped?' · '+source.skipped+' duplicates skipped':''}</p>`:''}
    <div class="group" id="methods">${methodBox()}</div>
    ${btn('store','Save sample','primary large','check','','id="store" disabled')}
    </div></section></div></div>`;
    setupTrim()
}
async function discardSource(){clearTimeout(reportTimeout);stop();source=null;await api('dropSource')}
async function importVoice(op='import',q={},files=null,title=''){
    if(source&&op!=='offset'&&await ask('Replace the current selection?','Your cut and transcript will be cleared.','Replace')!=='yes')return;
    if(op==='offset'&&importText&&await ask('Load another section?','The transcript will be cleared.','Load section')!=='yes')return;
    if(isWriter())await remember();
    stop();
    const data=await run('Checking audio','Checking the selected files on this PC',()=>api(op,q,'',files),'checking');
    if(!data)return;
    if(data.cancelled){toast('Import cancelled. No files were added.');return}
    if(data.duplicate){duplicateNotice(data);return}
    clearTimeout(reportTimeout);
    if(data.batch){
        source=null;await navigate('samples');previewBatch(data);return
    }
    source=data;start=0;end=source.seconds;
    importText=op!=='offset'?data.text||'':'';
    importMode=importText?'full':'vector';stamp='';importLanguage='Japanese';
    if(op!=='offset')importName=(title||data.suggested||source.name.replace(/\.[^.]*$/,'')).slice(0,64);
    await navigate('import')
}
function duplicateNotice(item){
    toast(`Duplicate skipped. This audio is already saved as “${item.match}”.`)
}
function releaseBatch(){
    if(!batch)return;
    const token=batch.token;
    batch=null;
    api('dropBatch',{token}).catch(error)
}
function importRows(rows){
    return `<div class="importResults copy">${rows.map(([name,reason])=>`<div><b>${esc(name)}</b><p>${esc(reason)}</p></div>`).join('')}</div>`
}
function previewBatch(data){
    const report=data.normal;
    const join=data.parts?.length>1;
    if(!report.count&&!data.long&&!join){
        const allDuplicates=report.duplicates.length===data.total;
        modal(allDuplicates?`${plural(data.total,'duplicate')} skipped`:'No new samples',`
            <p>${allDuplicates?'These files are already in Samples.':'No audio was added. Check the details below.'}</p>
            ${importRows([...report.duplicates,...report.skipped])}
            <div class="foot">${btn('close','Done','primary')}</div>`);
        return
    }
    batch=data;
    modal('Import audio',`
        ${join?`<div class="mergeChoice"><div><b>One voice across several files?</b><small>Review, reorder and combine ${data.parts.length} different clips.</small></div>${btn('combineImport','Combine into one','solid','wave')}</div>`:''}
        <p>${plural(data.total,'file')} selected. ${report.count||data.long?'Import as separate samples below.':'There are no new standalone samples.'}</p>
        <div ${report.count||data.long?'':'hidden'}>
        <div class="batchMethods" role="radiogroup" aria-label="Cloning method for all new samples">
            <label class="selectbox"><input type="radio" name="batchMode" value="full"><span><b>Audio + transcript</b><small>Transcribe locally with Whisper</small></span></label>
            <label class="selectbox"><input type="radio" name="batchMode" value="vector" checked><span><b>Audio only</b><small>Save without a transcript</small></span></label>
        </div>
        <div id="batchSpeech" hidden>
            <label for="batchLanguage">Reference language</label>
            <select id="batchLanguage">${D.languages.map(k=>option(k,k,'Japanese')).join('')}</select>
            <small>Clips with no detected words will be skipped.</small>
        </div>
        ${data.long?`<div><label for="batchTrim">Longer than 30 minutes (${data.long})</label><select id="batchTrim"><option value="skip">Skip so I can trim them separately</option><option value="trim">Use the first 30 minutes</option></select></div>`:''}
        </div><div id="batchSummary" class="group" aria-live="polite"></div>
        <div class="foot">${btn('close','Cancel','btn')}${btn('startBatch','Import','primary','upload','',report.count||data.long?'':'hidden')}</div>`);
    const trim=$('#batchTrim');
    const button=$('[data-act="startBatch"]');
    function updateMode(){
        const full=$('[name="batchMode"]:checked').value==='full';
        const plan=trim?.value==='trim'?data.trim:report;
        $('#batchSpeech').hidden=!full;
        button.disabled=!plan.count;
        button.innerHTML=icon(full?'mic':'upload',17)+(full?'Transcribe &amp; import ':'Import ')+plural(plan.count,'sample')
    }
    function updatePlan(){
        const plan=trim?.value==='trim'?data.trim:report;
        $('#batchSummary').innerHTML=`
            ${plan.duplicates.length?`<details class="batchInfo duplicates"><summary>${plural(plan.duplicates.length,'duplicate')} will be skipped</summary><p class="duplicateHint">Studio compares the audio itself. Different clips can share a filename.</p>${importRows(plan.duplicates)}</details>`:''}
            ${plan.skipped.length?`<details class="batchInfo"><summary>${plural(plan.skipped.length,'file')} ${plan.duplicates.length?'also ':''}will be skipped</summary>${importRows(plan.skipped)}</details>`:''}
            ${plan.count?`<small>Original files stay in place.</small>`:'<small>No new samples with this setting.</small>'}`;
        updateMode()
    }
    $('.batchMethods').onchange=updateMode;
    if(trim)trim.onchange=updatePlan;
    updatePlan()
}
async function startBatch(){
    if(!batch)return;
    const opts={token:batch.token,trim:$('#batchTrim')?.value==='trim',
        mode:$('[name="batchMode"]:checked').value,language:$('#batchLanguage').value};
    const full=opts.mode==='full';
    batch=null;
    const r=await run(full?'Transcribing locally':'Importing samples',full?'Starting Whisper on this PC':'Saving new voices on this PC',()=>api('importBatch',opts),true);
    await refreshLocal();resetList();renderList();
    const duplicateMessage=r.duplicates.length?` · ${plural(r.duplicates.length,'duplicate')} skipped`:'';
    const title='Imported '+plural(r.saved,'sample')+(full&&r.saved?' with '+(r.saved===1?'a transcript':'transcripts'):'');
    if(!r.skipped.length&&!r.remaining&&!r.trimmed.length&&!r.issue){
        toast(title+duplicateMessage);return
    }
    const details=[...r.duplicates,...r.skipped,...r.trimmed.map(n=>[n,'Used the first 30 minutes.'])];
    const summary=[
        r.duplicates.length&&plural(r.duplicates.length,'duplicate')+' skipped',
        r.skipped.length&&plural(r.skipped.length,'file')+' skipped',
        r.trimmed.length&&plural(r.trimmed.length,'file')+' trimmed',
        r.remaining&&r.remaining+' left unprocessed'
    ].filter(Boolean).join(' · ');
    modal(title,`
        ${r.issue?`<p class="warn">${esc(r.issue)}</p>`:''}
        <p>${esc(summary)}</p>
        ${details.length?importRows(details):''}
        <div class="foot">${btn('close','Done','primary')}</div>`)
}
async function storeSample(){
    if(!validClip)return;
    if(importMode==='full'&&!txt(importText)){$('#transcript').focus();throw Error('Enter the words or use Audio only.')}
    const v=await api('clone',{...selectParams(),name:importName,mode:importMode,text:importText});
    source=null;await refreshLocal();await navigate('samples');
    if(v.duplicate){duplicateNotice(v);return}
    toast('Saved '+v.name+' in Samples.')
}
function selectedAudioOnly(){
    return results.filter(r=>selectedIds.has(r.id)&&r.v&&!r.v.voiceText.trim()).map(r=>r.v)
}
function transcribeButton(){
    const count=selectedAudioOnly().length;
    if(!count)return btn('transcribeSelection','Already transcribed','ghost slim','check','All selected samples already have transcripts','disabled');
    return btn('transcribeSelection','Transcribe locally','primary slim','mic')
}
function transcribeSelection(){
    const count=selectedAudioOnly().length;
    if(!count)return;
    const existing=selectedIds.size-count;
    const status=existing?selectedIds.size+' selected · '+count+' audio only · '+existing+' already transcribed':plural(count,'audio-only sample')+' selected';
    modal('Transcribe locally',`
        <p>${status}</p>
        <div id="sampleSpeech"><label for="sampleLanguage">Reference language</label>
            <select id="sampleLanguage">${D.languages.map(k=>option(k,k,'Japanese')).join('')}</select>
            <small>Choose Auto to detect the language of each sample.</small>
        </div>
        <p>Whisper runs on this PC and only fills in missing transcripts. Audio files and character links stay unchanged.</p>
        <div class="foot">${btn('close','Cancel','btn')}${btn('startTranscription','Transcribe '+plural(count,'sample'),'primary','mic')}</div>`)
}
async function startTranscription(){
    const targets=selectedAudioOnly();
    if(!targets.length||!$('#sampleLanguage'))return;
    const language=$('#sampleLanguage').value;
    const samples=targets.map(({key,wav})=>({key,wav}));
    const already=selectedIds.size-targets.length;
    const result=await run('Transcribing locally','Starting Whisper on this PC',()=>api('transcribeSamples',{samples,language}),'samples');
    const finished=new Set([...result.updated,...result.existing]);
    const names=new Map(targets.map(v=>[v.key,v.name]));
    await refreshLocal();
    selectedIds.clear();anchorId='';
    for(const key of names.keys())if(!finished.has(key))selectedIds.add(key);
    renderRows();
    const title='Transcribed '+plural(result.updated.length,'sample');
    const kept=already+result.existing.length;
    if(!result.issue&&!result.remaining&&!result.failures.length){
        toast(title+(kept?' · '+kept+' already transcribed':''));return
    }
    const summary=[
        kept&&kept+' already transcribed',
        result.failures.length&&result.failures.length+' skipped',
        result.remaining&&result.remaining+' left unprocessed'
    ].filter(Boolean).join(' · ');
    modal(title,`
        ${result.issue?`<p class="warn">${esc(result.issue)}</p>`:''}
        <p>${esc(summary)}</p>
        ${result.failures.length?importRows(result.failures.map(([key,reason])=>[names.get(key)||'Unavailable sample',reason])):''}
        ${selectedIds.size?'<small>Unfinished samples are still selected for retry.</small>':''}
        <div class="foot">${btn('close','Done','primary')}</div>`)
}
function hasSampleEdits(){
    return !!(editing&&(editing.changed||editing.proposal||editing.pending||editing.saving))
}
function releaseEditor(){
    const e=editing;
    editing=null;
    if(e?.pending&&!e.stopping)api('stopSuggestion').catch(error)
}
function sampleReview(key){
    // Keep the order stable when a correction changes a search hit, name or character.
    let keys,selected=false;
    if(screen==='samples'){
        selected=selectedIds.size>1&&selectedIds.has(key);
        keys=results.filter(r=>!selected||selectedIds.has(r.id)).map(r=>r.id)
    }else{
        // A search in the picker can hide the voice already assigned to the script.
        const query=sampleMatch(byKey(clones,key),voiceQuery)?voiceQuery:'';
        keys=pickerSamples(query).map(v=>v.key)
    }
    if(!keys.includes(key))keys=[key];
    return {keys,selected,moved:false,updated:false}
}
function reviewButtons(review,index){
    const n=review.keys.length;
    return `<div class="row sampleNav" role="group" aria-label="Review samples">
        ${btn('samplePrev','Previous','btn slim','next','Previous sample · Alt+Left','aria-keyshortcuts="Alt+ArrowLeft"')}
        <small id="samplePosition" aria-live="polite">${index+1} of ${n}${review.selected?' selected':''}</small>
        ${btn('sampleNext','Next','btn slim','next','Next sample · Alt+Right','aria-keyshortcuts="Alt+ArrowRight"')}
    </div>`
}
function finishReview(e){
    if(!e)return;
    if(screen==='samples'&&(e.review.moved||e.review.updated))renderRows(e.sample.key);
    if(screen==='record'&&e.review.updated)refreshRecordVoice()
}
async function stepSample(step,save=false){
    const e=editing;
    if(!e||e.pending||e.saving||e.proposal||e.conflict||$('#question').open)return;
    const key=e.review.keys[e.index+step];
    if(!key)return;
    if(e.changed&&!save){
        const decision=ask('Save your changes?','You edited “'+e.sample.name+'”.',
            'Save and continue','Keep editing','Discard changes');
        $('#question [value="no"]').focus();
        const choice=await decision;
        if(choice==='no'||editing!==e)return;
        save=choice==='yes'
    }
    if(e.changed&&save&&!(await saveSampleEdits(true)))return;
    if(editing!==e)return;
    e.review.moved=true;
    editSample(key,e.review);
    $('#editTranscript').focus({preventScroll:true})
}
function reviewKey(e){
    if(!editing||e.isComposing||e.shiftKey||e.metaKey||$('#question').open)return false;
    let action;
    if(e.altKey&&!e.ctrlKey)action=({ArrowLeft:'samplePrev',ArrowRight:'sampleNext'})[e.key];
    if(e.ctrlKey&&!e.altKey){
        if(e.key==='Enter'){
            const atEnd=editing.index===editing.review.keys.length-1;
            action=atEnd?'saveEdit':editing.changed?'saveNext':'sampleNext'
        }
        if(e.key.toLowerCase()==='s')action='saveEdit'
    }
    if(!action)return false;
    e.preventDefault();
    const button=$(`[data-act="${action}"]`);
    if(!e.repeat&&button&&!button.hidden&&!button.disabled)button.click();
    return true
}
function editSample(key,review=null){
    const v=byKey(clones,key);
    if(!v)throw Error('This sample has changed.');
    releaseEditor();
    review=review||sampleReview(key);
    const index=review.keys.indexOf(key);
    editing={sample:v,review,index,pending:false,stopping:false,saving:false,conflict:false,proposal:'',undo:null,note:'',warn:false};
    modal('Edit sample',`
        <div class="spread"><span class="tag">${kindName(v)}</span><small id="editMode"></small></div>
        ${player({kind:'clone',voice:key},v.name,v)}
        <div class="editWords">
            <div class="spread wrap">
                <label for="editTranscript">Transcript</label>
                <div class="row editTools">
                    <select id="editLanguage" aria-label="Reference language" title="Language spoken in this sample">${D.languages.map(k=>option(k,k,editLanguage)).join('')}</select>
                    ${btn('editWhisper','Transcribe locally','solid slim','mic')}
                </div>
            </div>
            <textarea id="editTranscript" class="jp" rows="3" maxlength="60000" spellcheck="false" aria-describedby="editHint" placeholder="Type the words or transcribe this clip locally…"></textarea>
            <div class="row editStatus">
                <small id="editHint" role="status"></small>
                ${btn('undoWhisper','Undo','ghost slim','','Undo transcript replacement','hidden')}
                <small id="editCount"></small>
            </div>
            <div id="editSuggestion" hidden>
                <div class="spread wrap"><b>Whisper suggestion</b><div class="row">
                    ${btn('keepWords','Keep mine','ghost slim')}${btn('useWords','Use suggestion','solid slim','check')}
                </div></div>
                <p class="jp copy"></p>
            </div>
        </div>
        <div><label for="editName">Sample name</label><input id="editName" maxlength="64" value="${esc(v.name)}"></div>
        <div><label for="editWho">Character <small>Optional</small></label><select id="editWho">${whoOptions(v.who,'No character')}${v.who&&!person(v.who)?option(v.who,'Previously linked character (offline)',v.who):''}</select></div>
        <div class="foot editFoot">
            ${btn('copySample','Trim a copy','ghost slim')}
            ${btn('close','Cancel','ghost')}
            ${btn('saveEdit','Save changes','primary','check','Save and close · Ctrl+S','aria-keyshortcuts="Control+S"')}
            ${btn('saveNext','Save & next','primary','check','Save & next · Ctrl+Enter','aria-keyshortcuts="Control+Enter" hidden')}
        </div>`,false,reviewButtons(review,index));
    const field=$('#editTranscript');
    field.value=v.voiceText;
    field.oninput=()=>{
        editing.undo=null;editing.note='';editing.warn=false;updateSampleEditor()
    };
    $('#editLanguage').onchange=e=>{
        editLanguage=e.target.value;
        editing.note='';editing.warn=false;updateSampleEditor()
    };
    $('#editName').oninput=$('#editWho').oninput=updateSampleEditor;
    updateSampleEditor()
}
function updateSampleEditor(){
    const e=editing;
    if(!e)return;
    const v=e.sample,field=$('#editTranscript'),hasWords=!!field.value.trim();
    const changed=field.value!==v.voiceText||$('#editName').value!==v.name||$('#editWho').value!==(v.who||'');
    e.changed=changed;
    const locked=e.saving||e.conflict;
    $('#editMode').textContent=hasWords?'Audio + transcript':'Audio only';
    $('#editCount').textContent=field.value.length+' / 60,000';
    const run=$('[data-act="editWhisper"]');
    const mode=e.stopping?'stopping':e.pending?'working':'idle';
    if(mode!==run.dataset.mode){
        run.dataset.mode=mode;
        run.innerHTML=e.pending?icon('stop',15)+(e.stopping?'Stopping…':'Stop transcription'):icon('mic',17)+'Transcribe locally'
    }
    run.disabled=locked||e.stopping||!!e.proposal;
    $('#editLanguage').disabled=locked||e.pending||!!e.proposal;
    field.readOnly=e.saving;
    $('#editName').readOnly=e.saving;
    $('#editWho').disabled=e.saving;
    const hint=$('#editHint');
    hint.textContent=e.conflict?'This sample changed elsewhere. Copy your edits and reopen it.':
        e.stopping?'Stopping Whisper…':e.pending?'Transcribing on this PC…':
        e.proposal?'Compare the suggestion below with your text.':
        e.note||(hasWords?'Match the spoken words. Changes apply to new recordings.':
            v.voiceText?'Saving now will switch this sample to Audio only.':'Leave blank for Audio only.');
    hint.classList.toggle('warn',!!(e.conflict||e.warn||(!hasWords&&v.voiceText&&!e.pending&&!e.proposal)));
    hint.classList.toggle('accent',e.pending);
    $('[data-act="undoWhisper"]').hidden=locked||e.pending||!!e.proposal||e.undo===null;
    $('#editSuggestion').hidden=!e.proposal;
    const suggestion=$('#editSuggestion p');
    if(suggestion.textContent!==e.proposal)suggestion.textContent=e.proposal;
    const copy=$('[data-act="copySample"]');
    copy.disabled=locked||changed||e.pending||!!e.proposal;
    copy.title=copy.disabled?'Finish your edits before trimming a copy.':'Trim a separate copy of this audio.';
    const paused=locked||e.pending||!!e.proposal,last=e.index>=e.review.keys.length-1;
    $('[data-act="samplePrev"]').disabled=paused||e.index===0;
    $('[data-act="sampleNext"]').disabled=paused||last;
    const save=$('[data-act="saveEdit"]'),next=$('[data-act="saveNext"]');
    next.hidden=!changed||last;
    next.disabled=paused||next.hidden;
    save.disabled=paused;
    save.className=next.hidden?'primary':'btn';
    const caption=next.hidden?'Save changes':'Save & close';
    if(save.lastChild.textContent!==caption)save.lastChild.textContent=caption;
}
function applySuggestedWords(words){
    const field=$('#editTranscript');
    editing.undo=field.value;
    field.value=words;
    editing.proposal='';
    editing.note='Review the words, then save changes.';
    editing.warn=false;
    updateSampleEditor();field.focus();field.setSelectionRange(0,0)
}
async function transcribeEditor(){
    const e=editing;
    if(!e||e.stopping||e.saving||e.conflict||e.proposal)return;
    if(e.pending){
        e.stopping=true;updateSampleEditor();
        await api('stopSuggestion');return
    }
    const {key,wav}=e.sample;
    const language=$('#editLanguage').value;
    const field=$('#editTranscript');
    e.pending=true;e.note='';e.warn=false;
    updateSampleEditor();
    try{
        const result=await api('suggestTranscript',{key,wav,language});
        if(editing!==e)return;
        if(result.cancelled||e.stopping){e.note='Transcription stopped.';return}
        if(!result.text){
            e.note='No words detected. Check the language or type the words.';e.warn=true;return
        }
        // The user can type while Whisper is working. Compare with the current field.
        if(!field.value.trim())applySuggestedWords(result.text);
        else if(field.value.trim()===result.text)e.note='Whisper matched your transcript.';
        else e.proposal=result.text
    }catch(err){
        e.note=err.message||'Could not transcribe this sample.';e.warn=true
    }finally{
        e.pending=false;e.stopping=false;
        if(editing===e)updateSampleEditor()
    }
}
async function saveSampleEdits(stayOpen=false){
    const e=editing,button=$('[data-act="saveEdit"]');
    if(!e||!button||button.disabled)return;
    const {key,name,who,voiceText,wav}=e.sample;
    const changes={key,single:true,name:$('#editName').value,who:$('#editWho').value,voiceText:$('#editTranscript').value,
        expected:{name,who:who||'',voiceText,wav}};
    e.saving=true;updateSampleEditor();
    let result;
    try{result=await api('editClone',changes)}
    finally{e.saving=false;if(editing===e)updateSampleEditor()}
    if(result.sample){
        const index=clones.findIndex(v=>v.key===key);
        if(index>=0)clones[index]=result.sample
    }else updateData(result);
    e.review.updated=true;
    if(editing!==e||!$('#pop').open)return;
    if(result.conflict){e.conflict=true;updateSampleEditor();return}
    if(stayOpen)return true;
    close();
    toast(changes.voiceText===voiceText?'Sample updated.':changes.voiceText.trim()?'Transcript saved.':'Saved as Audio only.')
}
async function sampleAction(a,k,b){
    switch(a){
    case 'adjustParts':return source.reopen();
    case 'combineSelected':return combineDialog(false);
    case 'combineImport':return combineDialog(true);
    case 'choose':return importVoice();
    case 'previewTrim':return play(b);
    case 'resetTrim':stop();start=0;end=source.seconds;drawTrim(true);return;
    case 'transcribe':return transcribe();
    case 'offset':return importVoice('offset',{offset:+$('#offset').value});
    case 'store':return storeSample();
    case 'startBatch':return startBatch();
    case 'transcribeSelection':return transcribeSelection();
    case 'startTranscription':return startTranscription();
    case 'editSample':return editSample(k);
    case 'editWhisper':return transcribeEditor();
    case 'keepWords':
        editing.proposal='';editing.note='Kept your text.';updateSampleEditor();$('#editTranscript').focus();return;
    case 'useWords':if(editing.proposal)applySuggestedWords(editing.proposal);return;
    case 'undoWhisper':
        if(editing.undo===null)return;
        $('#editTranscript').value=editing.undo;editing.undo=null;editing.note='';editing.warn=false;
        updateSampleEditor();$('#editTranscript').focus();return;
    case 'copySample':return importVoice('fromClip',{kind:'clone',voice:editing.sample.key},null,editing.sample.name.slice(0,58)+' copy');
    case 'samplePrev':return stepSample(-1);
    case 'sampleNext':return stepSample(1);
    case 'saveNext':return stepSample(1,true);
    case 'saveEdit':return saveSampleEdits();
    }
}
window.addEventListener('dragover',e=>{
    e.preventDefault();if(!busy&&screen==='samples'&&!$('#pop').open)$('#main').classList.add('dragging')
});
window.addEventListener('dragleave',e=>{if(!e.relatedTarget)$('#main').classList.remove('dragging')});
window.addEventListener('drop',e=>{
    e.preventDefault();$('#main').classList.remove('dragging');
    if(!busy&&screen==='samples'&&!$('#pop').open&&!$('#question').open&&e.dataTransfer.files.length)
        importVoice('import',{},Array.from(e.dataTransfer.files)).catch(error)
});
function methodBox(){
    return [['full','Audio + transcript','Use the words in the selected clip for a closer match.'],['vector','Audio only','No transcript needed.']].map(([k,t,p])=>
        `<label class="selectbox ${importMode===k?'':'off'}"><input type="radio" name="method" value="${k}" ${importMode===k?'checked':''}><span><b>${t}</b><small>${p}</small></span></label>`).join('')+
    (importMode==='full'?`<div><label for="refLang">Reference language</label><div class="flex"><select id="refLang">${D.languages.map(k=>option(k,k,importLanguage)).join('')}</select>${btn('transcribe','Transcribe locally','solid','mic','',source?'':'disabled')}</div></div>
    <div><label for="transcript">Words in the selected clip</label><textarea rows="3" maxlength="60000" id="transcript" spellcheck="false" placeholder="Type the words here, or use Transcribe locally.">${esc(importText)}</textarea></div>
    <p class="small" id="verify">${esc(stamp||'Check names, pauses and punctuation before saving.')}</p>`:'');
}
function selectParams(){return {id:source.id,start,end,language:importLanguage}}
function setupTrim(){
    const trim=$('#trim');
    let drag=null;
    const at=e=>clamp((e.clientX-trim.getBoundingClientRect().left)/trim.clientWidth*source.seconds,0,source.seconds);
    trim.onpointerdown=e=>{
        stop();const t=at(e);
        let part=e.target.id;
        if(!['left','right','region'].includes(part))part=t<start?'left':'right';
        drag={part,t,start,end};trim.setPointerCapture(e.pointerId);
        trim.onpointermove(e);
    };
    trim.onpointermove=e=>{
        if(!drag)return;
        let n=at(e);
        if(drag.part==='left')start=clamp(n,0,end-.2);
        else if(drag.part==='right')end=clamp(n,start+.2,source.seconds);
        else {const len=drag.end-drag.start;start=clamp(drag.start+n-drag.t,0,source.seconds-len);end=start+len}
        drawTrim(true);
    };
    trim.onlostpointercapture=()=>drag=null;
    $('#start').onchange=e=>{start=clamp(+e.target.value,0,end-.2);stop();drawTrim(true)};
    $('#end').onchange=e=>{end=clamp(+e.target.value,start+.2,source.seconds);stop();drawTrim(true)};
    drawTrim(false)
}
let validClip=false;
function drawTrim(adjusted){
    const s=100*start/source.seconds,t=100*end/source.seconds;
    $('#start').value=start.toFixed(3);$('#end').value=end.toFixed(3);
    $('#region').style.left=s+'%';$('#region').style.width=(t-s)+'%';
    $('#left').style.left=`max(0px, calc(${s}% - 6px))`;$('#right').style.left=`min(calc(100% - 11px), calc(${t}% - 6px))`;
    $('#length').textContent=dur(end-start);
    if(adjusted&&importText){stamp='Selection changed. Check the transcript against the new cut.';if($('#verify'))$('#verify').textContent=stamp}
    clearTimeout(reportTimeout);validClip=false;$('#store').disabled=true;
    const params=selectParams();
    reportTimeout=setTimeout(async()=>{
        const r=await api('analyze',params);
        if(!$('#clipreport')||!source||source.id!==params.id||start!==params.start||end!==params.end)return;
        validClip=!r.errors.length;$('#store').disabled=!validClip;
        $('#clipreport').innerHTML=`<span class="${validClip?'teal':'warn'}">${validClip?'Ready to save':esc(r.errors.join(' '))}</span> <span class="warn">${esc(r.warnings.join(' '))}</span>`;
    },120);
}
async function transcribe(){
    const r=await run('Transcribing reference','Listening with local Whisper',()=>api('transcribe',selectParams()));
    if(!r.text){toast('No words detected. Try another section or type the words yourself.',true);return}
    if(importText&&await ask('Use this transcription?',r.text,'Use text','Keep mine')!=='yes')return;
    stamp='Whisper · '+r.language.toUpperCase()+' · Review names and punctuation against the audio.';
    importText=r.text;$('#methods').innerHTML=methodBox();$('#transcript').focus()
}
