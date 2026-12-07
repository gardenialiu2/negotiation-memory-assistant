/* Emits mono PCM about once per second. Flush acknowledgements establish turn boundaries.
   Also posts {type:'pause'} once each time speech is followed by about 0.6 s of quiet, so the page can end a
   segment between sentences. Quiet is judged against a slowly tracked noise floor, not a fixed level. */
class PCMRecorder extends AudioWorkletProcessor {
  constructor() {
    super(); this.parts = []; this.length = 0; this.floor = 0.004; this.quiet = 0; this.spoke = false;
    this.port.onmessage = ({data}) => { if (data.type === 'flush') { this.emit(); this.port.postMessage({type:'flushed', token:data.token}); } };
  }
  emit() {
    if (!this.length) return;
    const pcm = new Float32Array(this.length); let offset=0;
    for (const part of this.parts) { pcm.set(part,offset); offset+=part.length; }
    this.parts=[]; this.length=0;
    this.port.postMessage({type:'pcm',pcm}, [pcm.buffer]);
  }
  process(inputs) {
    const channels=inputs[0];
    if (channels && channels.length && channels[0].length) {
      const mono=new Float32Array(channels[0].length);
      for (const channel of channels) for(let i=0;i<mono.length;i++) mono[i]+=channel[i]/channels.length;
      this.parts.push(mono);this.length+=mono.length;
      let energy=0; for(let i=0;i<mono.length;i++) energy+=mono[i]*mono[i];
      const rms=Math.sqrt(energy/mono.length);
      if(rms<this.floor) this.floor=rms; else if(rms<this.floor*4) this.floor+=(rms-this.floor)*0.0005;
      if(rms>Math.max(0.008,this.floor*3.5)){this.spoke=true;this.quiet=0;}
      else{this.quiet+=mono.length;if(this.spoke&&this.quiet>=sampleRate*0.6){this.spoke=false;this.port.postMessage({type:'pause'});}}
      if(this.length>=sampleRate) this.emit();
    }
    return true;
  }
}
registerProcessor('pcm-recorder',PCMRecorder);
