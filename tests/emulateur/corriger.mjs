// rp2040js vide sa file d'envoi série instantanément, ce qui bloque MicroPython
// dans ses interruptions. On lui donne le rythme d'un vrai port à 115200 bauds.
import fs from 'fs';
const file = new URL('node_modules/rp2040js/dist/esm/peripherals/uart.js', import.meta.url);
let s = fs.readFileSync(file, 'utf8');
if (!s.includes('txAlarm')) {
  const swap = (a, b) => { if (s.split(a).length !== 2) throw new Error('uart.js a changé : ' + a); s = s.replace(a, b); };
  swap('(this.rxFIFO.empty ? RXFE : 0) | TXFE;', '(this.rxFIFO.empty ? RXFE : 0) | (this.txN ? 0x8 : TXFE) | (this.txN >= 32 ? 0x20 : 0);');
  swap('        this.interruptStatus |= UARTTXINTR;\n', '');
  const at = s.indexOf('case UARTDR:', s.indexOf('writeUint32'));
  const line = s.indexOf('\n', at) + 1;
  s = s.slice(0, line) + `                this.txN = (this.txN || 0) + 1;
                if (!this.txAlarm) { this.txAlarm = this.rp2040.clock.createAlarm(() => {
                    this.txN--; if (this.txN) this.txAlarm.schedule(86800);
                    if (this.txN === 16 || this.txN === 0) { this.interruptStatus |= UARTTXINTR; this.checkInterrupts(); } }); }
                if (this.txN === 1) this.txAlarm.schedule(86800);
` + s.slice(line);
  fs.writeFileSync(file, s);
}
