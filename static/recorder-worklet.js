/* Emits mono PCM about once per second. Flush acknowledgements establish turn boundaries. */
class PCMRecorder extends AudioWorkletProcessor {
  constructor() {
    super(); this.parts = []; this.length = 0;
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
      if(this.length>=sampleRate) this.emit();
    }
    return true;
  }
}
registerProcessor('pcm-recorder',PCMRecorder);
