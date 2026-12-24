# PiKVM Portable V3.2 - enregistrer comme main.py sur le RP2040-Zero
from machine import Pin
hold = Pin(2, Pin.OUT, value=1)
import os
external=0

def sha(data):
    import hashlib,binascii
    return binascii.hexlify(hashlib.sha256(data).digest()).decode()

def boot_ok():
    if external==1:
        os.rename('trial32.py','active32.py')
        os.sync()

def run(hold,boot_ok,external,sha):
    from machine import Pin
    from machine import SoftI2C
    from neopixel import NeoPixel
    from time import ticks_ms as now, ticks_diff as diff, sleep_ms as wait
    import framebuf
    start = now()
    button = Pin(5, Pin.IN, Pin.PULL_UP)  # Q3 inverse le poussoir
    a = Pin(3, Pin.IN, Pin.PULL_UP)
    b = Pin(4, Pin.IN, Pin.PULL_UP)
    led = NeoPixel(Pin(16, Pin.OUT), 1)
    def rgb(r,g,b):
        led[0] = (r,g,b)
        led.write()

    print("PiKVM DIAG V3.2 - GP6 SDA / GP7 SCL")
    for i in range(5):
        rgb(22,0,22)
        wait(150)
        rgb(0,0,0)
        wait(150)

    # Etat AB, fronts A, fronts B, somme signee, transitions invalides.
    # Les rebonds peuvent augmenter le nombre brut de fronts.
    transition = (0,-1,1,0, 1,0,0,-1, -1,0,0,1, 0,1,-1,0)
    enc = [(a.value()<<1)|b.value(),0,0,0,0]
    def rotate(pin):
        state = (a.value()<<1)|b.value()
        change = state ^ enc[0]
        if change & 2:
            enc[1] += 1
        if change & 1:
            enc[2] += 1
        if change == 3:
            enc[4] += 1
        enc[3] += transition[4*enc[0]+state]
        enc[0] = state
    for p in (a,b):
        p.irq(handler=rotate, trigger=Pin.IRQ_RISING | Pin.IRQ_FALLING, hard=True)

    bus = SoftI2C(sda=Pin(6),scl=Pin(7),freq=50000,timeout=5000)
    def gauge():
        # MAX17043/48 1S, lecture seule. Pas de reset ni de QuickStart.
        try:
            v = int.from_bytes(bus.readfrom_mem(0x36,2,2),'big')/12800
            soc = int.from_bytes(bus.readfrom_mem(0x36,4,2),'big')/256
            if 2 <= v <= 4.35 and soc <= 110:
                return v,min(100,soc)
        except OSError:
            pass
        return None

    oled = None
    def send(addr,packet):
        if bus.writeto(addr,packet) != len(packet):
            raise OSError("OLED NACK")
    def cmd(addr,*args):
        send(addr,bytes((0,)+args))
    def init():
        for addr in (0x3c,0x3d):
            try:
                cmd(addr,0xae,0xd5,0x80,0xa8,63,0xd3,0,0x40,0x8d,0x14,
                    0x20,0,0xa1,0xc8,0xda,0x12,0x81,0x50,0xd9,0xf1,
                    0xdb,0x30,0x2e,0xa4,0xa6)
                return addr
            except OSError:
                pass
        return None
    # Une ligne de 8 pixels par transfert pour limiter le temps de blocage.
    packet = bytearray(129)
    packet[0] = 0x40
    fb = framebuf.FrameBuffer(memoryview(packet)[1:],128,8,framebuf.MONO_VLSB)
    cache = [None]*8
    def show(lines):
        for i,line in enumerate(lines):
            if cache[i] != line:
                fb.fill(0)
                fb.text(line[:16],0,0,1)
                cmd(oled,0x21,0,127,0x22,i,i)
                send(oled,packet)
                cache[i] = line

    from machine import UART
    live = Pin(11, Pin.IN, Pin.PULL_DOWN)
    # Sequence de fin Linux. Etapes 0=repos, 1=haut, 2=bas, 3=haut final.
    from machine import disable_irq, enable_irq
    sig = [0,now(),0,0]
    passes = 0
    def edge(pin):
        t = now()
        d = diff(t,sig[1])
        sig[1] = t
        if pin.value():
            if sig[0]==2 and 75<=d<=145:
                sig[3]=d
                sig[0]=3
            else:
                sig[0]=1 if d>=250 else 0
        elif sig[0]==1 and 75<=d<=145:
            sig[2]=d
            sig[0]=2
        else:
            sig[0]=0
    live.irq(handler=edge,trigger=Pin.IRQ_RISING | Pin.IRQ_FALLING,hard=True)
    uart = UART(0, baudrate=115200, bits=8, parity=None, stop=1,
                tx=Pin(12), rx=Pin(13), timeout=0, rxbuf=512)
    def frame(text):
        raw = text.encode()
        return raw + ("*%02X\n" % (sum(raw)&255)).encode()

    # Transfert local. Pas de REPL UART ni de reset a chaud.
    import os, binascii
    try:
        import hashlib
    except ImportError:
        hashlib = None
    transfer = None
    deadline = None
    press_start = None
    def reply(msg):
        uart.write(frame(msg))
    def update(parts):
        nonlocal transfer, deadline
        op,seq = parts[:2]
        if len(seq)!=8 or len(binascii.unhexlify(seq))!=4:
            return
        if op=='INFO32':
            reply("STATE32,%s,%d,%d,%d,%d,%d,%d"%(seq,live.value(),button.value(),
                hold.value(),deadline is not None,hasattr(hashlib,'sha256'),external))
            return
        if op=='ARM32':
            if (deadline is None and transfer is None and not live.value()
                and stable==0 and not button.value() and diff(now(),changed)>250):
                irq=disable_irq()
                try:
                    sig[0]=0
                    sig[1]=now()
                    deadline=now()
                finally:
                    enable_irq(irq)
                reply('ARMED32,'+seq)
            return
        if op=='CANCEL32':
            deadline=None
            transfer=None
            reply('OK32,'+seq)
            return
        if deadline is not None or not hasattr(hashlib,'sha256'):
            return
        if op=='BEGIN32':
            size=int(parts[2])
            if (press_start is None or diff(now(),press_start)<1500 or not button.value()
                    or not 1<=size<=32768 or len(parts[3])!=64):
                return
            transfer=[size,parts[3],bytearray(),now()]
        elif transfer is not None and op=='DATA32':
            block=binascii.unhexlify(parts[3])
            if int(parts[2])!=len(transfer[2]) or len(block)>32 or len(transfer[2])+len(block)>transfer[0]:
                return
            transfer[2].extend(block)
            transfer[3]=now()
        elif transfer is not None and op=='END32':
            size,digest,src,_=transfer
            transfer=None
            if len(src)!=size or sha(src)!=digest or not src.startswith(b'# PIKVM-APP32\n'):
                return
            with open('new32.tmp','wb') as f:
                if f.write(src)!=size:
                    return
            os.sync()
            with open('new32.tmp','rb') as f:
                if sha(f.read())!=digest:
                    return
            os.rename('new32.tmp','next32.py')
            os.sync()
            reply('SAVED32,'+seq+','+digest)
            return
        else:
            return
        reply('OK32,'+seq)

    data = measure = draw = last = None
    buf = b""
    sample = button.value()
    changed = now()
    stable = None
    armed = False
    clicks = position = count = 0
    confirmed = False
    previous = ""
    boot_ok()
    while True:
        t = now()
        if deadline is not None and diff(t,deadline)>=120000:
            deadline=None
        if transfer is not None and diff(t,transfer[3])>=10000:
            transfer=None
        raw = button.value()
        if raw != sample:
            sample = raw
            changed = t
        if not raw:
            press_start=None
        elif press_start is None:
            press_start=t
        if sample != stable and diff(t,changed) >= 35:
            stable = sample
            if not stable:
                armed = True
            elif armed:
                clicks += 1
        cut=False
        irq = disable_irq()
        try:
            if (sig[0]==3 and live.value() and diff(now(),sig[1])>=160
                    and stable==0 and button.value()==0 and diff(now(),changed)>=40):
                sig[0]=4
                passes += 1
                if deadline is not None and 0<=diff(now(),deadline)<120000:
                    hold.value(0)
                    cut=True
        finally:
            enable_irq(irq)
        if cut:
            while True:
                wait(1000)
        if deadline is not None and sig[0] in (1,2,3) and diff(t,sig[1])<200:
            wait(2)
            continue
        delta = enc[3]
        if delta % 4 == 0:
            position = (-delta)//4
        if measure is None or diff(t,measure) >= 2000:
            measure = t
            data = gauge()
            if oled is None:
                oled = init()
                cache = [None]*8
        if uart.any():
            buf += uart.read(192) or b""
        while b"\n" in buf:
            line,buf = buf.split(b"\n",1)
            try:
                payload,check = line.split(b"*")
                if len(payload)>96 or len(check)!=2 or sum(payload)&255 != int(check,16):
                    continue
                if payload.split(b",",1)[0].endswith(b"32"):
                    update(payload.decode().split(","))
                    continue
                tag,seq,ip,cpu,temp,used,total,ack = payload.decode().split(",")
                if tag!="PING3X" or len(seq)!=8 or len(ip)>15:
                    continue
                int(seq,16)
                if not all(32<=x<=126 for x in payload):
                    continue
                c,h,u,m = int(cpu),int(temp),int(used),int(total)
                if not (0<=c<=100 and -400<=h<=1500 and 0<=u<=m<=65536):
                    continue
                confirmed = previous != "" and ack==previous
                previous = seq
                info = (ip,"CPU %d%% %dC"%(c,round(h/10)),"RAM %d/%dM"%(u,m))
                last = now()
                count += 1
                mv,soc = (round(data[0]*1000),round(data[1])) if data else (-1,-1)
                uart.write(frame("PONG3X,%s,%d,%d,%d,%d,%d,%d" %
                                 (seq,mv,soc,position,clicks,int(stable==1),live.value()) + ",%d,%d,%d"%(passes,sig[2],sig[3])))
            except (ValueError,UnicodeError,OverflowError,OSError,IndexError,MemoryError,AttributeError):
                pass
        if len(buf)>128:
            buf=b""
        if draw is None or diff(t,draw)>=120:
            draw=t
            online = last is not None and diff(t,last)<4000
            status = ("UART OK 2 SENS" if confirmed else "RX OK / TX ?") if online else (
                "ATTENTE DU PI" if not count else "UART PERDU")
            if not online:
                confirmed=False
                previous=""
                last = None
            lines = ["PiKVM UART V3.2",status]
            lines += list(info) if online else ["GP12 TX GP13 RX","115200 8N1","HOLD actif"]
            lines += ["%.2fV  %d%%"%(data[0],round(data[1])) if data else "MAX indisponible",
                      "EC11 %+d C%d"%(position,clicks),
                      "Appui sans arret" if stable else "RX %d G11=%d"%(count,live.value())]
            lines[0]="V3.2 "+("ARME" if deadline is not None else "PROTEGE")
            lines[2]="GP11=%d OK=%d"%(live.value(),passes)
            lines[3]="H%d L%d ms"%(sig[2],sig[3])
            lines[4]="TRANSFERT" if transfer else "GP2 MAINTENU"
            if oled is not None:
                try:
                    first = cache[0] is None
                    show(lines)
                    if first:
                        cmd(oled,0xaf)
                except OSError:
                    oled=None
            if stable:
                rgb(0,0,24)
            elif oled is None:
                rgb(25,0,0)
            elif confirmed:
                rgb(0,14,0)
            elif online:
                rgb(0,14,14)
            else:
                rgb(25,9,0)
        wait(5)

# Un candidat interrompu avant boot_ok reste en quarantaine.
try:
    names=os.listdir()
    if 'next32.py' in names:
        os.rename('next32.py','trial32.py')
        os.sync()
        external=1
        import trial32 as app
    elif 'active32.py' in names:
        external=2
        import active32 as app
    if external:
        app.run(hold,boot_ok,external,sha)
    else:
        run(hold,boot_ok,external,sha)
except Exception as exc:
    hold.value(1)
    import sys
    sys.print_exception(exc)
    if external:
        if 'active32.py' in os.listdir() and (external==2 or 'trial32.py' not in os.listdir()):
            os.rename('active32.py','failed32.py')
            os.sync()
        # Aucun reset automatique. Le maintien doit rester haut.
        while True:
            import time
            time.sleep(1)
