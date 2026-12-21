document.addEventListener('contextmenu',e=>e.preventDefault());
document.addEventListener('copy',e=>e.preventDefault());
document.addEventListener('keydown',e=>{const k=e.key.toLowerCase();
 if(e.key==='PrintScreen'||(e.ctrlKey&&['s','p','u'].includes(k))||(e.metaKey&&e.shiftKey)){e.preventDefault();document.body.classList.add('blank');setTimeout(()=>document.body.classList.remove('blank'),1500);}});
document.addEventListener('visibilitychange',()=>document.body.classList.toggle('blank',document.hidden));
