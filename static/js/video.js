const p=document.getElementById('player');
if(p) fetch(p.dataset.src,{cache:'no-store'}).then(r=>r.ok?r.json():null).then(d=>{if(d&&d.src)p.innerHTML='<iframe src="'+d.src+'" allow="encrypted-media; picture-in-picture" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe>';}).catch(()=>{});
