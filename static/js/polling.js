// Polling helper
function startPolling(url, handler, interval=5000) {
  handler.pending = false;
  async function tick(){
    if(handler.pending) return;
    handler.pending = true;
    try{
      let res = await fetch(url);
      if(res.ok){
        let data = await res.json();
        handler(null, data);
      } else {
        handler(new Error('HTTP '+res.status));
      }
    } catch(e){ handler(e); }
    handler.pending = false;
    setTimeout(tick, interval);
  }
  tick();
}
