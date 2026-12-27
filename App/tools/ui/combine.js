'use strict';
// The bridge holds the prepared batch. The page receives no arbitrary file paths.
function combineDialog(importing){
    const from=importing?batch:null;
    const token=from?.token;
    const selected=importing?from.parts:results.filter(r=>r.v&&selectedIds.has(r.id)).map(({v})=>
        ({id:v.key,wav:v.wav,name:v.name,seconds:v.seconds,hasText:!!v.voiceText,text:v.voiceText}));
    const seen=new Set(),parts=[];
    for(const s of selected){
        const key=s.wav||s.id;
        if(!seen.has(key))parts.push({...s,start:0,end:s.seconds,open:false});
        seen.add(key)
    }
    if(parts.length<2){toast('Choose at least two different audio clips. Repeated audio is skipped.');return}
    const omitted=(importing?from.total:selected.length)-parts.length;
    const needsWhisper=importing&&$('[name="batchMode"]:checked')?.value==='full';
    const language=importing?$('#batchLanguage')?.value||'Japanese':'Japanese';
    let pause=180,adjusting=false;
    function show(){
        modal('Combine samples',`
        <p>Use clips of the same speaker in a similar voice. Listen and arrange them in the order you want. Originals stay unchanged.</p>
        ${omitted?`<small class="warn">${omitted} repeated or unavailable ${omitted===1?'file was':'files were'} left out. Already saved clips can still be used.</small>`:''}
        <div class="joinList" id="joinList" aria-label="Clips in playback order"></div>
        <div class="joinSettings"><div><label for="joinPause">Pause between clips</label>
        <select id="joinPause">${[[0,'None'],[100,'0.10 s'],[180,'0.18 s'],[300,'0.30 s'],[500,'0.50 s'],[1000,'1.00 s']].map(([n,l])=>option(String(n),l,String(pause))).join('')}</select></div>
        <div class="joinSummary"><b id="joinLength"></b><small id="joinHint"></small></div></div>
        <div class="foot spread"><button type="button" id="joinBack" class="btn">${importing&&!adjusting?'Back':'Cancel'}</button>
        <button type="button" id="joinContinue" class="primary">${icon('wave')} Preview combined sample</button></div>`,true);
        $('#joinBack').onclick=()=>importing&&!adjusting?previewBatch(from):close();
        $('#joinPause').onchange=e=>{pause=Number(e.target.value);update()};
        $('#joinContinue').onclick=()=>submit().catch(error);
        paint()
    }
    function update(){
        const length=parts.reduce((sum,p)=>sum+p.end-p.start,0)+Math.max(0,parts.length-1)*pause/1000;
        const bad=parts.some(p=>!Number.isFinite(p.start)||!Number.isFinite(p.end)||p.start<0||p.end>p.seconds||p.end-p.start<.14999);
        const problem=parts.length<2?'At least two different clips are needed.':bad?'Check start and end times. Keep at least 0.15 seconds per clip.':length<2.99999?'Use at least 3 seconds of audio in total.':length>1800.00001?'Trim or remove a clip to stay within 30 minutes.':'';
        const complete=parts.every(p=>p.hasText&&p.start===0&&p.end===p.seconds);
        $('#joinLength').textContent=parts.length+' clips · '+(Number.isFinite(length)?dur(length):'—');
        $('#joinHint').textContent=problem||(complete?'Transcripts will follow this order.':needsWhisper?'Whisper will transcribe the combined audio locally.':'You can transcribe the result locally before saving.');
        $('#joinHint').classList.toggle('warn',!!problem);
        $('#joinContinue').disabled=!!problem;
    }
    const action=(op,iconName,title,off=false)=>`<button class="icon move-${op}" data-join="${op}" aria-label="${title}" title="${title}" ${off?'disabled':''}>${icon(iconName,16)}</button>`;
    function paint(position=null){
        stop();
        const list=$('#joinList'),scroll=list.scrollTop;
        list.innerHTML=parts.map((p,i)=>`
        <div class="joinRow" data-index="${i}">
          <div class="joinLine"><small>${i+1}</small>
          <button class="play smallplay" data-join="play" aria-label="Play ${esc(p.name)}" title="Play clip">${icon('play',15)}</button>
          <b class="ellipsis" title="${esc(p.name)}">${esc(p.name)}</b>
          <button class="ghost slim trimPart" data-join="trim" aria-expanded="${p.open}" title="Trim this clip">${dur(p.end-p.start)} ${icon('edit',14)}</button>
          ${action('up','down','Move up',i===0)}${action('down','down','Move down',i===parts.length-1)}${action('remove','x','Leave out this clip',parts.length<=2)}</div>
          ${p.open?`<div class="joinCut"><label>Start (s)<input type="number" data-cut="start" min="0" step="0.001" max="${p.seconds}" value="${p.start}"></label>
          <label>End (s)<input type="number" data-cut="end" min="0" step="0.001" max="${p.seconds}" value="${p.end}"></label>
          <button class="btn slim" data-join="reset">Reset</button></div>`:''}
        </div>`).join('');
        list.scrollTop=scroll;
        if(position!==null)list.children[position]?.scrollIntoView({block:'nearest'});
        list.onclick=async e=>{
            const b=e.target.closest('[data-join]');if(!b||b.disabled)return;
            const i=+b.closest('[data-index]').dataset.index,p=parts[i],op=b.dataset.join;
            if(op==='play'){
                try{
                    const key='part-'+i;
                    if(active===key){stop();return}
                    stop();const id=mediaId;
                    const data=await api('partAudio',{token,item:{id:p.id,wav:p.wav}});
                    if(mediaId!==id||!b.isConnected)return;
                    active=key;audio.src=data;audio.currentTime=p.start;clipStop=p.end;
                    b.dataset.idle=b.innerHTML;b.classList.add('playing');b.innerHTML=icon('stop',15);
                    await audio.play();frame();
                }catch(err){if(b.isConnected){stop();error(err)}}
                return
            }
            if(op==='up'||op==='down'){
                const j=i+(op==='up'?-1:1);
                if(j>=0&&j<parts.length){[parts[i],parts[j]]=[parts[j],parts[i]];paint(j);return}
            }
            if(op==='remove'&&parts.length>2)parts.splice(i,1);
            if(op==='trim')p.open=!p.open;
            if(op==='reset'){p.start=0;p.end=p.seconds}
            paint(i);
        };
        list.oninput=e=>{
            if(!e.target.dataset.cut)return;
            stop();const row=e.target.closest('[data-index]'),p=parts[+row.dataset.index];
            p[e.target.dataset.cut]=e.target.valueAsNumber;
            const duration=p.end-p.start;
            row.querySelector('.trimPart').innerHTML=(Number.isFinite(duration)&&duration>0?dur(duration):'—')+' '+icon('edit',14);
            update()
        };
        update()
    }
    async function submit(){
        stop();
        if(adjusting&&importText&&importText!==source.text&&await ask('Update combined audio?','The new order will replace the edited transcript.','Update','Keep editing')!=='yes')return;
        const q={parts:parts.map(p=>({id:p.id,wav:p.wav,text:p.text,start:p.start,end:p.end===p.seconds?null:p.end})),pause,token};
        // Keep the batch alive if validation fails, so the user can adjust the same list.
        batch=null;
        let data;
        try{data=await run('Combining samples','Preparing a lossless preview',()=>api('combine',q))}
        catch(err){batch=adjusting?null:from;show();throw err}
        source=data;start=0;end=source.seconds;
        if(!adjusting){importName=data.suggested;importLanguage=language}
        const savedParts=parts.map(p=>({...p})),savedPause=pause;
        data.reopen=()=>{
            adjusting=true;pause=savedPause;
            parts.splice(0,parts.length,...savedParts.map(p=>({...p})));
            show()
        };
        importText=data.text||'';importMode=importText||needsWhisper?'full':'vector';
        stamp=importText?'Transcripts combined in playback order. Check the joins before saving.':'';
        await navigate('import');
        if(needsWhisper&&!importText)await transcribe()
    }
    show()
}
