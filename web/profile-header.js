/* Compact account selector for the existing Wynn Companion tracker. */
(() => {
  'use strict';
  const actions=document.querySelector('.top-actions');
  if(!actions||document.getElementById('wph-profile'))return;
  const box=document.createElement('div');box.id='wph-profile';box.className='wph-profile';
  box.innerHTML=`
    <button type="button" class="wph-trigger" data-wph="trigger" aria-expanded="false" aria-controls="wph-popover">
      <span class="wph-avatar" data-wph="avatar"><span data-wph="initials">?</span><img data-wph="base" alt="" hidden><img data-wph="overlay" alt="" hidden></span>
      <span class="wph-caption"><strong data-wph="name">Choose player</strong><span class="wph-sub"><span class="wph-class-icon" data-wph="icon">◇</span><span data-wph="characterName">Select character</span></span></span>
      <span class="wph-chevron" aria-hidden="true">⌄</span>
    </button>
    <section class="wph-popover" id="wph-popover" data-wph="popover" hidden aria-label="Player and character selection">
      <div class="wph-popover-heading"><strong>Player &amp; character</strong><button type="button" class="wph-close" data-wph="close" aria-label="Close profile menu">×</button></div>
      <label for="wph-player">Minecraft username or UUID</label><div class="wph-row"><input id="wph-player" data-wph="player" type="text" class="textfield" autocomplete="off" spellcheck="false" placeholder="Username or UUID"><button type="button" class="button primary small" data-wph="connect">Find</button></div>
      <label for="wph-character">Character to follow</label><select id="wph-character" data-wph="character" disabled><option value="">Connect a player first</option></select>
      <div class="wph-controls"><button type="button" class="button primary" data-wph="select" disabled>Use character</button></div>
      <p class="wph-status" role="status" data-wph="status"></p>
    </section>`;
  actions.append(box);
  const q=n=>box.querySelector('[data-wph="'+n+'"]');
  const trigger=q('trigger'),popover=q('popover'),player=q('player'),select=q('character');
  const base=q('base'),overlay=q('overlay'),initials=q('initials');
  let snapshot=null,currentUuid='',currentPlayer='',optionsSignature='',dirty=false,pending=false,message='';
  let latestMedia=null,mediaDeadline=0,mediaId='',visibleMedia='';
  const classes={WARRIOR:['⚔︎','warrior','Warrior'],KNIGHT:['⚔︎','warrior','Knight'],ARCHER:['➶','archer','Archer'],HUNTER:['➶','archer','Hunter'],
    MAGE:['✦','mage','Mage'],DARKWIZARD:['✦','mage','Dark Wizard'],ASSASSIN:['†','assassin','Assassin'],NINJA:['†','assassin','Ninja'],
    SHAMAN:['◈','shaman','Shaman'],SKYSEER:['◈','shaman','Skyseer']};
  function classInfo(c){
    if(!c)return ['◇','unknown','Select character'];
    const type=String(c.type||'').toUpperCase().replace(/[^A-Z]/g,'');
    const reskin=String(c.reskin||'').toUpperCase().replace(/[^A-Z]/g,'');
    const entry=classes[type]||classes[reskin]||['◇','unknown',c.type||'Character'];
    const name=classes[reskin]?.[2]||entry[2];
    return [entry[0],entry[1],name+(c.combatLevel?' · Lv. '+c.combatLevel:'')];
  }
  function text(node,value){if(node.textContent!==value)node.textContent=value;}
  function describe(c,s){
    const info=classInfo(c);
    return (c.nickname?c.nickname+' · ':'')+info[2]+' · '+c.uuid.slice(0,8)+
      (c.uuid===s.activeCharacter?' · Last active':'')+(!c.hasProfessions?' · No public professions':'');
  }
  function status(s){
    if(pending||s?.status==='working')return 'Syncing character data…';
    if(s?.error)return s.error;
    if(message)return message;
    if(!s?.player)return 'Connect a username or player UUID.';
    if(s.message)return s.message;
    if(s.selectedCharacter)return 'Following selected character.';
    return 'Choose which character to follow.';
  }
  base.addEventListener('load',()=>{if(currentUuid){base.hidden=false;initials.hidden=true;}});
  base.addEventListener('error',()=>{base.hidden=true;overlay.hidden=true;initials.hidden=false;});
  overlay.addEventListener('load',()=>{if(currentUuid)overlay.hidden=false;});
  overlay.addEventListener('error',()=>{overlay.hidden=true;});
  function render(s){
    if(!s)return;
    snapshot=s;
    const name=s.username||s.player||'Choose player';
    text(q('name'),name);
    const chosen=(s.characters||[]).find(c=>c.uuid===s.selectedCharacter);
    const info=classInfo(chosen);
    text(q('icon'),info[0]);q('icon').dataset.class=info[1];
    text(q('characterName'),info[2]);
    trigger.title=chosen?describe(chosen,s):'Choose a player and character';
    text(initials,(s.username||s.player||'?').slice(0,2).toUpperCase());
    const id=typeof s.playerUuid==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(s.playerUuid)?s.playerUuid:'';
    if(id!==currentUuid){
      currentUuid=id;
      base.hidden=true;overlay.hidden=true;initials.hidden=false;
      if(id){
        const url='/api/profile-skin?uuid='+encodeURIComponent(id);
        base.src=url;overlay.src=url;
      }else{base.removeAttribute('src');overlay.removeAttribute('src');}
    }
    const identity=s.player||'';
    if(identity!==currentPlayer){
      currentPlayer=identity;
      if(!dirty||document.activeElement!==player){player.value=s.username||identity;dirty=false;}
    }else if(!dirty&&document.activeElement!==player&&player.value!==(s.username||identity)){
      player.value=s.username||identity;
    }
    const sig=JSON.stringify([s.characters,s.activeCharacter,s.selectedCharacter]);
    if(sig!==optionsSignature){
      const old=select.value;
      select.replaceChildren(new Option(s.characters?.length?'Choose a character':'Connect a player first',''));
      for(const c of s.characters||[]){
        const option=new Option(describe(c,s),c.uuid);option.disabled=!c.hasProfessions;select.append(option);
      }
      select.value=[s.selectedCharacter,old,s.activeCharacter].find(x=>x&&s.characters?.some(c=>c.uuid===x&&c.hasProfessions))||'';
      optionsSignature=sig;
    }
    select.disabled=pending||!s.characters?.length;
    q('connect').disabled=pending||s.status==='working';
    q('select').disabled=pending||!select.value||select.value===s.selectedCharacter;
    text(q('status'),status(s));
  }
  function open(){
    popover.hidden=false;trigger.setAttribute('aria-expanded','true');
    if(!snapshot?.player)player.focus();
    else if(!select.disabled)select.focus();
  }
  function close(focus=false){popover.hidden=true;trigger.setAttribute('aria-expanded','false');if(focus)trigger.focus();}
  trigger.addEventListener('click',()=>popover.hidden?open():close());
  q('close').addEventListener('click',()=>close(true));
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!popover.hidden){e.preventDefault();close(true);}});
  const shortcut=document.createElement('button');shortcut.type='button';shortcut.className='button secondary small wph-settings-link';shortcut.textContent='Change player or character';
  shortcut.addEventListener('click',()=>{window.scrollTo({top:0});open();});
  // Leave the original event-bound controls alive, and keep a way to reach
  // them from Settings instead of replacing any existing tracker code.
  const settings=document.querySelector('.psync-settings');
  if(settings){
    const labels=['ps-player','ps-character'].map(id=>settings.querySelector('label[for="'+id+'"]'));
    if(labels.every(x=>x&&x.nextElementSibling?.classList.contains('psync-row'))){
      for(const label of labels){label.classList.add('wph-shelved');label.nextElementSibling.classList.add('wph-shelved');}
      const anchor=settings.querySelector('.psync-options');
      if(anchor)anchor.before(shortcut);else settings.append(shortcut);
    }
  }
  document.addEventListener('click',e=>{if(!popover.hidden&&!box.contains(e.target)&&e.target!==shortcut)close();});
  player.addEventListener('input',()=>{dirty=true;message='';});
  player.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();if(!q('connect').disabled)q('connect').click();}});
  select.addEventListener('change',()=>{message='';if(snapshot)render(snapshot);});
  async function submit(data,okMessage){
    if(pending||typeof action!=='function')return;
    pending=true;message='';if(snapshot)render(snapshot);
    try{
      // Use the same action, selection guards, state and toast system as the original UI.
      const ok=await action(data,okMessage);
      message=ok?'':'Action failed. See the dashboard message.';
      if(ok&&data.action==='profession_connect')dirty=false;
    }catch(e){message=e.message||'Action failed.';}
    finally{pending=false;update();if(snapshot)render(snapshot);}
  }
  q('connect').addEventListener('click',()=>{
    const name=player.value.trim();
    if(!name){message='Enter a username or player UUID.';text(q('status'),message);return;}
    submit({action:'profession_connect',player:name},'Player lookup requested.');
  });
  q('select').addEventListener('click',()=>{if(select.value)submit({action:'profession_select',character:select.value},'Character selected.');});

  // The media timer uses existing /api/state snapshots. No browser-side dice
  // rolls, extra external polling, or remote image URLs in the page.
  function updateMedia(data){
    const now=performance.now();
    if(data!==latestMedia){
      latestMedia=data;
      if(data?.active&&/^[a-f0-9]{32}$/.test(data.id)&&Number.isFinite(data.remainingMs)){
        mediaId=data.id;mediaDeadline=now+Math.max(0,data.remainingMs);
      }else{mediaId='';mediaDeadline=0;}
    }
    const id=mediaId&&now<mediaDeadline?mediaId:'';
    if(id!==visibleMedia){
      visibleMedia=id;
      if(id){
        document.body.style.setProperty('--wph-background-image','url("/api/profile-background?id='+id+'")');
        document.body.classList.add('wph-background-active');
      }else{
        document.body.classList.remove('wph-background-active');
        document.body.style.removeProperty('--wph-background-image');
      }
    }
  }
  function update(){
    const data=typeof state!=='undefined'?state:null;
    if(data?.professionSync)render(data.professionSync);
    updateMedia(data?.backgroundMedia);
  }
  update();
  setInterval(update,350);
  document.addEventListener('visibilitychange',update);
})();
