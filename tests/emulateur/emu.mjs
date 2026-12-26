// RP2040 émulé : vrai MicroPython, SSD1306, MAX17048, EC11, UART sur TCP.
// node emu.mjs <image flash> <port uart> <port contrôle>
import {RP2040, SimulatorClock, USBCDC, Simulator} from './rp.mjs';
import {bootromB1} from './bootrom.mjs';
import fs from 'fs';import net from 'net';
const [,, flashFile, uartPort, ctlPort] = process.argv;
// Fonctions d'écriture en flash dans rp2040/micropython-1.24.1.bin
const E = 0x20000504, P = 0x2000057c;
let sim, mcu, usb, log = '', cut = null, boots = 0;
const flash = fs.readFileSync(flashFile);
const oled = {ram: new Uint8Array(1024), on: false, contrast: 0, c0:0,c1:127,p0:0,p1:7,c:0,p:0, flip:false, inv:false, bytes:0};
let ledBits='', led=null, ledN=0;
const bat = {v: 3.92, soc: 76.4, crate: -4.2, ok: true, version: 0x0012};
const pins = {3:1, 4:1, 5:0, 11:0};
let uartSock = null, rx = [], nextRx = 0, uartOn = true, loss = 0;
function cmds(b) { // octets de commande SSD1306
  for (let i=0;i<b.length;) { const x=b[i++];
    if (x===0x21){oled.c0=oled.c=b[i++];oled.c1=b[i++];} else if (x===0x22){oled.p0=oled.p=b[i++];oled.p1=b[i++];}
    else if (x===0x81) oled.contrast=b[i++]; else if (x===0xae) oled.on=false; else if (x===0xaf) oled.on=true;
    else if (x===0xa0||x===0xa1) oled.flip=x===0xa0; else if (x===0xa6||x===0xa7) oled.inv=x===0xa7;
    else if (x===0xd9||x===0xdb) oled[x===0xd9?'d9':'db']=b[i++]; else if ([0x20,0xa8,0xd3,0xd5,0xd9,0xda,0xdb,0x8d].includes(x)) i++; }
}
function build() {
  sim = new Simulator(); mcu = sim.rp2040; boots++; cut = null;
  mcu.logger = {debug(){},info(){},warn(){},error(n,m){ if(!/BUSCTRL|not implemented/.test(m)) log += `[${n}] ${m}\n`; }};
  mcu.loadBootrom(bootromB1); mcu.flash.set(flash);
  oled.on=false; oled.ram.fill(0x55);
  usb = new USBCDC(mcu.usbCtrl); usb.onSerialData = d => { log += Buffer.from(d).toString(); if (log.length>200000) log=log.slice(-100000); };
  usb.onDeviceConnected = () => {};
  mcu.uart[0].onByte = b => { if (uartSock && uartOn && Math.random()>=loss) uartSock.write(Buffer.from([b])); };
  for (const n in pins) mcu.gpio[n].setInputValue(!!pins[n]);
  { let up=0,last=0; mcu.gpio[16].addListener(v => { const n=sim.clock.nanos; if (n-last>50000) ledBits=''; last=n; if (v===1) up=n; else if (up) { ledBits += n-up>600?'1':'0'; up=0; if (ledBits.length===24) { const x=parseInt(ledBits,2); led=[x>>8&255,x>>16,x&255]; ledBits=''; ledN++; } } }); }
  mcu.gpio[2].addListener(s => { if (s===0 && sim.clock.nanos>2e9 && cut===null) { cut = sim.clock.nanos/1e6; log += `\n*** GP2 BAS a ${cut|0} ms\n`; } });
  const bus = mcu.i2c[1]; let addr=0, mode=0, wr=[], ptr=0;
  const flushW = () => { if (addr===0x3c && wr.length) { if (wr[0]===0) cmds(wr.slice(1)); else if (wr[0]===0x40) for (const d of wr.slice(1)) { oled.ram[oled.p*128+oled.c]=d; oled.bytes++; if (++oled.c>oled.c1){oled.c=oled.c0; if(++oled.p>oled.p1)oled.p=oled.p0;} } } else if (addr===0x36 && wr.length) ptr=wr[0]; wr=[]; };
  const later = (us,f) => sim.clock.createAlarm(f).schedule(us*1000);
  const T = () => 9e6/(125e6/(bus.sclHighPeriod+bus.sclLowPeriod+10));
  bus.onStart = () => { flushW(); bus.completeStart(); };
  bus.onConnect = (a,m) => { addr=a; mode=m; later(T(),()=>bus.completeConnect(a===0x3c || (a===0x36&&bat.ok))); };
  bus.onWriteByte = v => { wr.push(v); later(T(),()=>bus.completeWrite(true)); };
  bus.onReadByte = () => { const r={2:Math.round(bat.v*12800),4:Math.round(bat.soc*256),8:bat.version,0x16:Math.round(bat.crate/0.208)&0xffff}; const w=r[ptr&~1]??0; const v=(ptr&1)?w&255:w>>8; ptr++; later(T(),()=>bus.completeRead(v)); };
  bus.onStop = () => { flushW(); bus.completeStop(); };
  mcu.core.PC = 0x10000000;
}
function slice(ms) { // exécute ms millisecondes simulées
  const end = sim.clock.nanos + ms*1e6, core = mcu.core, clock = sim.clock;
  while (clock.nanos < end) {
    if (core.waiting) { clock.tick(Math.min(clock.nanosToNextAlarm || 1000, 20000)); if (rx.length && clock.nanos>=nextRx) {} }
    else {
      const pc = core.PC;
      if (pc===E) { const o=core.registers[0], n=core.registers[1]; mcu.flash.fill(255,o,o+n); flash.fill(255,o,o+n); core.PC = core.LR & ~1; clock.tick(3e6); continue; }
      if (pc===P) { const o=core.registers[0]; let s=core.registers[1]; const n=core.registers[2]; for(let i=0;i<n;i++){const v=mcu.readUint8(s+i)&mcu.flash[o+i]; mcu.flash[o+i]=v; flash[o+i]=v;} core.PC=core.LR&~1; clock.tick(3e5*Math.ceil(n/256)); continue; }
      clock.tick(core.executeInstruction()*8);
    }
    if (rx.length && clock.nanos>=nextRx) { nextRx = Math.max(nextRx, clock.nanos-1e5)+86800; mcu.uart[0].feedByte(rx.shift()); }
  }
}
build();
net.createServer(s => { uartSock = s; s.setNoDelay(true); s.on('data', d => { if (uartOn) for (const b of d) if (Math.random()>=loss) rx.push(b); }); s.on('error',()=>{}); s.on('close',()=>{ if (uartSock===s) uartSock=null; }); }).listen(+uartPort,'127.0.0.1');
const Q = []; // actions planifiées {t, f}
const at = (dt,f) => { Q.push({t: sim.clock.nanos/1e6+dt, f}); Q.sort((a,b)=>a.t-b.t); };
const setPin = (n,v) => { pins[n]=v; mcu.gpio[n].setInputValue(!!v); };
let rotEnd = 0;
function rot(n, gap=20) { // n crans, gap ms par cran ; sens + : A mène
  const seq = n>0 ? [[1,0],[0,0],[0,1],[1,1]] : [[0,1],[0,0],[1,0],[1,1]]; let t = Math.max(0, rotEnd - sim.clock.nanos/1e6);
  for (let k=0;k<Math.abs(n);k++) for (const [a,b] of seq) { t += gap/4; at(t,()=>{setPin(3,a);setPin(4,b);}); }
  rotEnd = sim.clock.nanos/1e6 + t;
}
net.createServer(s => { let b=''; s.on('error',()=>{}); s.on('data', d => { b+=d; let i; while ((i=b.indexOf('\n'))>=0) { const m=JSON.parse(b.slice(0,i)); b=b.slice(i+1); let r={};
  if (m.rot) rot(m.rot, m.gap); if (m.press) { at(0,()=>setPin(5,1)); at(m.press,()=>setPin(5,0)); } if (m.down) setPin(5,1); if (m.up) setPin(5,0);
  if (m.pin!==undefined) setPin(m.pin,m.v); if (m.bat) Object.assign(bat,m.bat); if (m.uart!==undefined) uartOn=m.uart; if (m.loss!==undefined) loss=m.loss;
  if (m.poweroff) { at(1000,()=>setPin(11,1)); at(1100,()=>setPin(11,0)); at(1200,()=>setPin(11,1)); }
  if (m.powercycle) { setPin(11,0); rx=[]; Q.length=0; rotEnd=0; nextRx=0; build(); }
  if (m.save) fs.writeFileSync(m.save, flash);
  r = {led, ledN, ms: sim.clock.nanos/1e6|0, cut, boots, on: oled.on, contrast: oled.contrast, d9: oled.d9, db: oled.db, bytes: oled.bytes, ram: Buffer.from(oled.ram).toString('hex')}; if (m.log) r.log=log; if (m.clear) log='';
  s.write(JSON.stringify(r)+'\n'); } }); }).listen(+ctlPort,'127.0.0.1');
let wall = performance.now(), simT = 0, stat = 0;
(function loop() {
  const t0 = performance.now();
  while (performance.now()-t0 < 20) {
    if (simT > performance.now()-wall) break; // jamais plus vite que le réel
    const now = sim.clock.nanos/1e6; while (Q.length && Q[0].t<=now) Q.shift().f();
    slice(1); simT += 1;
  }
  const lag = performance.now()-wall-simT; if (lag > 100) wall += lag-100;
  (simT > performance.now()-wall) ? setTimeout(loop,1) : setImmediate(loop);
})();
