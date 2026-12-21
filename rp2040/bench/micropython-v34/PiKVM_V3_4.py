#!/usr/bin/env python3
"""PiKVM Rev C. V3.4 - gestion de la molette et de l OLED."""
import argparse,fcntl,hashlib,os,re,secrets,select,subprocess,sys,termios,time,tty
from pathlib import Path
from contextlib import contextmanager
cfg=Path('/boot/config.txt')
overlay='dtoverlay=gpio-poweroff,gpiopin=17,active_delay_ms=100,inactive_delay_ms=100,timeout_ms=10000'
section='\n[all]\n# PiKVM Portable V3.2\n'+overlay+'\n'
def require(ok,msg):
    if not ok:
        raise SystemExit(msg)
def command(*args):
    return subprocess.check_output(args,text=True).strip()
def frame(txt):
    raw=txt.encode()
    return raw+('*%02X\n'%(sum(raw)&255)).encode()
@contextmanager
def port():
    dev='/dev/ttyAMA0'
    require('console=ttyAMA0' not in Path('/proc/cmdline').read_text(),'Console serie active')
    require(subprocess.run(['fuser',dev]).returncode==1,'UART occupe ou inaccessible')
    fd=os.open(dev,os.O_NOCTTY|os.O_RDWR|os.O_NONBLOCK)
    try:
        fcntl.ioctl(fd,termios.TIOCEXCL)
        old=termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            p=termios.tcgetattr(fd)
            p[4]=p[5]=termios.B115200
            p[2]&=~termios.CRTSCTS
            termios.tcsetattr(fd,termios.TCSAFLUSH,p)
            yield fd
        finally:
            termios.tcsetattr(fd,termios.TCSANOW,old)
    finally:
        os.close(fd)
def ask(fd,op,reply,*args):
    seq=secrets.token_hex(4)
    msg=frame(','.join([op,seq,*map(str,args)]))
    require(os.write(fd,msg)==len(msg),'Ecriture incomplete')
    end=time.monotonic()+3
    buf=b''
    while time.monotonic()<end:
        if not select.select([fd],[],[],max(0,end-time.monotonic()))[0]:
            break
        buf+=os.read(fd,256)
        while b'\n' in buf:
            line,buf=buf.split(b'\n',1)
            raw=line.split(b'*')[0].decode('ascii','ignore')
            parts=raw.split(',')
            if frame(raw)==line+b'\n' and parts[:2]==[reply,seq]:
                return parts[2:]
    raise SystemExit('Aucune confirmation pour '+op+' (version, bouton, UART ou fichier)')
def status(fd):
    vals=list(map(int,ask(fd,'INFO32','STATE32')))
    require(len(vals)==6,'Reponse inconnue')
    print('GP11=%d bouton=%d HOLD=%d arme=%d SHA256=%d application=%d'%tuple(vals))
    require(vals[2]==1 and vals[3]==0,'Maintien ou armement inattendu')
    return vals
def upload(fd,path,state):
    require(state[4]==1,'SHA256 indisponible sur ce MicroPython')
    src=apps[path] if path in apps else Path(path).read_bytes()
    require(src.startswith(b'# PIKVM-APP32\n') and len(src)<=32768,'Application APP32 requise, LF')
    compile(src,'candidate','exec')
    digest=hashlib.sha256(src).hexdigest()
    input('Maintenir le bouton de la molette, puis taper Entree en le gardant appuye ')
    time.sleep(2)
    ask(fd,'BEGIN32','OK32',len(src),digest)
    print('Relacher le bouton. Transfert en cours.')
    for i in range(0,len(src),32):
        ask(fd,'DATA32','OK32',i,src[i:i+32].hex())
    require(ask(fd,'END32','SAVED32')==[digest],'SHA256 non confirme')
    print('SHA256 verifie',digest,'Activation au prochain demarrage du RP2040.')
def verify():
    require(cfg.read_bytes().endswith(section.encode()),'Configuration V3.2 absente')
    pin=command('pinctrl','get','17')
    print(pin)
    require({'op','lo'}<=set(pin.split()),'GPIO17 attendu en sortie basse')
    drivers=[]
    for d in Path('/sys/bus/platform/devices').iterdir():
        n=d/'of_node'
        if not (n/'compatible').exists() or not (d/'driver').exists():
            continue
        if b'gpio-poweroff' in (n/'compatible').read_bytes().split(b'\0'):
            drivers.append(n)
    require(len(drivers)==1,'Pilote gpio-poweroff non confirme')
    node=drivers[0]
    gp=(node/'gpios').read_bytes()
    require(len(gp)==12 and int.from_bytes(gp[4:],'big')==17<<32,'GPIO ou polarite incorrect')
    for key,value in [('active-delay-ms',100),('inactive-delay-ms',100),('timeout-ms',10000)]:
        require(int.from_bytes((node/key).read_bytes(),'big')==value,key+' inattendu')
    for mount in ['/','/boot']:
        require('ro' in command('findmnt','-n','-o','OPTIONS',mount).split(','),mount+' en ecriture')
    print('Pilote et temporisations verifies')

apps={'v32':"# PIKVM-APP32\ndef run(hold,boot_ok,external,sha):\n    from machine import Pin\n    from machine import SoftI2C\n    from neopixel import NeoPixel\n    from time import ticks_ms as now, ticks_diff as diff, sleep_ms as wait\n    import framebuf\n    start = now()\n    button = Pin(5, Pin.IN, Pin.PULL_UP)  # Q3 inverse le poussoir\n    a = Pin(3, Pin.IN, Pin.PULL_UP)\n    b = Pin(4, Pin.IN, Pin.PULL_UP)\n    led = NeoPixel(Pin(16, Pin.OUT), 1)\n    def rgb(r,g,b):\n        led[0] = (r,g,b)\n        led.write()\n\n    print(\"PiKVM DIAG V3.2 - GP6 SDA / GP7 SCL\")\n    for i in range(5):\n        rgb(22,0,22)\n        wait(150)\n        rgb(0,0,0)\n        wait(150)\n\n    # Etat AB, fronts A, fronts B, somme signee, transitions invalides.\n    # Les rebonds peuvent augmenter le nombre brut de fronts.\n    transition = (0,-1,1,0, 1,0,0,-1, -1,0,0,1, 0,1,-1,0)\n    enc = [(a.value()<<1)|b.value(),0,0,0,0]\n    def rotate(pin):\n        state = (a.value()<<1)|b.value()\n        change = state ^ enc[0]\n        if change & 2:\n            enc[1] += 1\n        if change & 1:\n            enc[2] += 1\n        if change == 3:\n            enc[4] += 1\n        enc[3] += transition[4*enc[0]+state]\n        enc[0] = state\n    for p in (a,b):\n        p.irq(handler=rotate, trigger=Pin.IRQ_RISING | Pin.IRQ_FALLING, hard=True)\n\n    bus = SoftI2C(sda=Pin(6),scl=Pin(7),freq=50000,timeout=5000)\n    def gauge():\n        # MAX17043/48 1S, lecture seule. Pas de reset ni de QuickStart.\n        try:\n            v = int.from_bytes(bus.readfrom_mem(0x36,2,2),'big')/12800\n            soc = int.from_bytes(bus.readfrom_mem(0x36,4,2),'big')/256\n            if 2 <= v <= 4.35 and soc <= 110:\n                return v,min(100,soc)\n        except OSError:\n            pass\n        return None\n\n    oled = None\n    def send(addr,packet):\n        if bus.writeto(addr,packet) != len(packet):\n            raise OSError(\"OLED NACK\")\n    def cmd(addr,*args):\n        send(addr,bytes((0,)+args))\n    def init():\n        for addr in (0x3c,0x3d):\n            try:\n                cmd(addr,0xae,0xd5,0x80,0xa8,63,0xd3,0,0x40,0x8d,0x14,\n                    0x20,0,0xa1,0xc8,0xda,0x12,0x81,0x50,0xd9,0xf1,\n                    0xdb,0x30,0x2e,0xa4,0xa6)\n                return addr\n            except OSError:\n                pass\n        return None\n    # Une ligne de 8 pixels par transfert pour limiter le temps de blocage.\n    packet = bytearray(129)\n    packet[0] = 0x40\n    fb = framebuf.FrameBuffer(memoryview(packet)[1:],128,8,framebuf.MONO_VLSB)\n    cache = [None]*8\n    def show(lines):\n        for i,line in enumerate(lines):\n            if cache[i] != line:\n                fb.fill(0)\n                fb.text(line[:16],0,0,1)\n                cmd(oled,0x21,0,127,0x22,i,i)\n                send(oled,packet)\n                cache[i] = line\n\n    from machine import UART\n    live = Pin(11, Pin.IN, Pin.PULL_DOWN)\n    # Sequence de fin Linux. Etapes 0=repos, 1=haut, 2=bas, 3=haut final.\n    from machine import disable_irq, enable_irq\n    sig = [0,now(),0,0]\n    passes = 0\n    def edge(pin):\n        t = now()\n        d = diff(t,sig[1])\n        sig[1] = t\n        if pin.value():\n            if sig[0]==2 and 75<=d<=145:\n                sig[3]=d\n                sig[0]=3\n            else:\n                sig[0]=1 if d>=250 else 0\n        elif sig[0]==1 and 75<=d<=145:\n            sig[2]=d\n            sig[0]=2\n        else:\n            sig[0]=0\n    live.irq(handler=edge,trigger=Pin.IRQ_RISING | Pin.IRQ_FALLING,hard=True)\n    uart = UART(0, baudrate=115200, bits=8, parity=None, stop=1,\n                tx=Pin(12), rx=Pin(13), timeout=0, rxbuf=512)\n    def frame(text):\n        raw = text.encode()\n        return raw + (\"*%02X\\n\" % (sum(raw)&255)).encode()\n\n    # Transfert local. Pas de REPL UART ni de reset a chaud.\n    import os, binascii\n    try:\n        import hashlib\n    except ImportError:\n        hashlib = None\n    transfer = None\n    deadline = None\n    press_start = None\n    def reply(msg):\n        uart.write(frame(msg))\n    def update(parts):\n        nonlocal transfer, deadline\n        op,seq = parts[:2]\n        if len(seq)!=8 or len(binascii.unhexlify(seq))!=4:\n            return\n        if op=='INFO32':\n            reply(\"STATE32,%s,%d,%d,%d,%d,%d,%d\"%(seq,live.value(),button.value(),\n                hold.value(),deadline is not None,hasattr(hashlib,'sha256'),external))\n            return\n        if op=='ARM32':\n            if (deadline is None and transfer is None and not live.value()\n                and stable==0 and not button.value() and diff(now(),changed)>250):\n                irq=disable_irq()\n                try:\n                    sig[0]=0\n                    sig[1]=now()\n                    deadline=now()\n                finally:\n                    enable_irq(irq)\n                reply('ARMED32,'+seq)\n            return\n        if op=='CANCEL32':\n            deadline=None\n            transfer=None\n            reply('OK32,'+seq)\n            return\n        if deadline is not None or not hasattr(hashlib,'sha256'):\n            return\n        if op=='BEGIN32':\n            size=int(parts[2])\n            if (press_start is None or diff(now(),press_start)<1500 or not button.value()\n                    or not 1<=size<=32768 or len(parts[3])!=64):\n                return\n            transfer=[size,parts[3],bytearray(),now()]\n        elif transfer is not None and op=='DATA32':\n            block=binascii.unhexlify(parts[3])\n            if int(parts[2])!=len(transfer[2]) or len(block)>32 or len(transfer[2])+len(block)>transfer[0]:\n                return\n            transfer[2].extend(block)\n            transfer[3]=now()\n        elif transfer is not None and op=='END32':\n            size,digest,src,_=transfer\n            transfer=None\n            if len(src)!=size or sha(src)!=digest or not src.startswith(b'# PIKVM-APP32\\n'):\n                return\n            with open('new32.tmp','wb') as f:\n                if f.write(src)!=size:\n                    return\n            os.sync()\n            with open('new32.tmp','rb') as f:\n                if sha(f.read())!=digest:\n                    return\n            os.rename('new32.tmp','next32.py')\n            os.sync()\n            reply('SAVED32,'+seq+','+digest)\n            return\n        else:\n            return\n        reply('OK32,'+seq)\n\n    data = measure = draw = last = None\n    buf = b\"\"\n    sample = button.value()\n    changed = now()\n    stable = None\n    armed = False\n    clicks = position = count = 0\n    confirmed = False\n    previous = \"\"\n    boot_ok()\n    while True:\n        t = now()\n        if deadline is not None and diff(t,deadline)>=120000:\n            deadline=None\n        if transfer is not None and diff(t,transfer[3])>=10000:\n            transfer=None\n        raw = button.value()\n        if raw != sample:\n            sample = raw\n            changed = t\n        if not raw:\n            press_start=None\n        elif press_start is None:\n            press_start=t\n        if sample != stable and diff(t,changed) >= 35:\n            stable = sample\n            if not stable:\n                armed = True\n            elif armed:\n                clicks += 1\n        cut=False\n        irq = disable_irq()\n        try:\n            if (sig[0]==3 and live.value() and diff(now(),sig[1])>=160\n                    and stable==0 and button.value()==0 and diff(now(),changed)>=40):\n                sig[0]=4\n                passes += 1\n                if deadline is not None and 0<=diff(now(),deadline)<120000:\n                    hold.value(0)\n                    cut=True\n        finally:\n            enable_irq(irq)\n        if cut:\n            while True:\n                wait(1000)\n        if deadline is not None and sig[0] in (1,2,3) and diff(t,sig[1])<200:\n            wait(2)\n            continue\n        delta = enc[3]\n        if delta % 4 == 0:\n            position = (-delta)//4\n        if measure is None or diff(t,measure) >= 2000:\n            measure = t\n            data = gauge()\n            if oled is None:\n                oled = init()\n                cache = [None]*8\n        if uart.any():\n            buf += uart.read(192) or b\"\"\n        while b\"\\n\" in buf:\n            line,buf = buf.split(b\"\\n\",1)\n            try:\n                payload,check = line.split(b\"*\")\n                if len(payload)>96 or len(check)!=2 or sum(payload)&255 != int(check,16):\n                    continue\n                if payload.split(b\",\",1)[0].endswith(b\"32\"):\n                    update(payload.decode().split(\",\"))\n                    continue\n                tag,seq,ip,cpu,temp,used,total,ack = payload.decode().split(\",\")\n                if tag!=\"PING3X\" or len(seq)!=8 or len(ip)>15:\n                    continue\n                int(seq,16)\n                if not all(32<=x<=126 for x in payload):\n                    continue\n                c,h,u,m = int(cpu),int(temp),int(used),int(total)\n                if not (0<=c<=100 and -400<=h<=1500 and 0<=u<=m<=65536):\n                    continue\n                confirmed = previous != \"\" and ack==previous\n                previous = seq\n                info = (ip,\"CPU %d%% %dC\"%(c,round(h/10)),\"RAM %d/%dM\"%(u,m))\n                last = now()\n                count += 1\n                mv,soc = (round(data[0]*1000),round(data[1])) if data else (-1,-1)\n                uart.write(frame(\"PONG3X,%s,%d,%d,%d,%d,%d,%d\" %\n                                 (seq,mv,soc,position,clicks,int(stable==1),live.value()) + \",%d,%d,%d\"%(passes,sig[2],sig[3])))\n            except (ValueError,UnicodeError,OverflowError,OSError,IndexError,MemoryError,AttributeError):\n                pass\n        if len(buf)>128:\n            buf=b\"\"\n        if draw is None or diff(t,draw)>=120:\n            draw=t\n            online = last is not None and diff(t,last)<4000\n            status = (\"UART OK 2 SENS\" if confirmed else \"RX OK / TX ?\") if online else (\n                \"ATTENTE DU PI\" if not count else \"UART PERDU\")\n            if not online:\n                confirmed=False\n                previous=\"\"\n                last = None\n            lines = [\"PiKVM UART V3.2\",status]\n            lines += list(info) if online else [\"GP12 TX GP13 RX\",\"115200 8N1\",\"HOLD actif\"]\n            lines += [\"%.2fV  %d%%\"%(data[0],round(data[1])) if data else \"MAX indisponible\",\n                      \"EC11 %+d C%d\"%(position,clicks),\n                      \"Appui sans arret\" if stable else \"RX %d G11=%d\"%(count,live.value())]\n            lines[0]=\"V3.2 \"+(\"ARME\" if deadline is not None else \"PROTEGE\")\n            lines[2]=\"GP11=%d OK=%d\"%(live.value(),passes)\n            lines[3]=\"H%d L%d ms\"%(sig[2],sig[3])\n            lines[4]=\"TRANSFERT\" if transfer else \"GP2 MAINTENU\"\n            if oled is not None:\n                try:\n                    first = cache[0] is None\n                    show(lines)\n                    if first:\n                        cmd(oled,0xaf)\n                except OSError:\n                    oled=None\n            if stable:\n                rgb(0,0,24)\n            elif oled is None:\n                rgb(25,0,0)\n            elif confirmed:\n                rgb(0,14,0)\n            elif online:\n                rgb(0,14,14)\n            else:\n                rgb(25,9,0)\n        wait(5)\n".encode(),'v34':"# PIKVM-APP32\ndef run(hold,boot_ok,external,sha):\n    from machine import Pin\n    from machine import SoftI2C\n    from neopixel import NeoPixel\n    from time import ticks_ms as now, ticks_diff as diff, sleep_ms as wait\n    import framebuf\n    start = now()\n    button = Pin(5, Pin.IN, Pin.PULL_UP)  # Q3 inverse le poussoir\n    a = Pin(3, Pin.IN, Pin.PULL_UP)\n    b = Pin(4, Pin.IN, Pin.PULL_UP)\n    led = NeoPixel(Pin(16, Pin.OUT), 1)\n    def rgb(r,g,b):\n        led[0] = (r,g,b)\n        led.write()\n\n    print(\"PiKVM DIAG V3.4 - GP6 SDA / GP7 SCL\")\n    for i in range(5):\n        rgb(0,22,18)\n        wait(150)\n        rgb(0,0,0)\n        wait(150)\n\n    # Etat AB, fronts A, fronts B, somme signee, transitions invalides.\n    # Les rebonds peuvent augmenter le nombre brut de fronts.\n    transition = (0,-1,1,0, 1,0,0,-1, -1,0,0,1, 0,1,-1,0)\n    enc = [(a.value()<<1)|b.value(),0,0,0,0]\n    def rotate(pin):\n        state = (a.value()<<1)|b.value()\n        change = state ^ enc[0]\n        if change & 2:\n            enc[1] += 1\n        if change & 1:\n            enc[2] += 1\n        if change == 3:\n            enc[4] += 1\n        enc[3] += transition[4*enc[0]+state]\n        enc[0] = state\n    for p in (a,b):\n        p.irq(handler=rotate, trigger=Pin.IRQ_RISING | Pin.IRQ_FALLING, hard=True)\n\n    bus = SoftI2C(sda=Pin(6),scl=Pin(7),freq=50000,timeout=5000)\n    def gauge():\n        # MAX17043/48 1S, lecture seule. Pas de reset ni de QuickStart.\n        try:\n            v = int.from_bytes(bus.readfrom_mem(0x36,2,2),'big')/12800\n            soc = int.from_bytes(bus.readfrom_mem(0x36,4,2),'big')/256\n            if 2 <= v <= 4.35 and soc <= 110:\n                return v,min(100,soc)\n        except OSError:\n            pass\n        return None\n\n    oled = None\n    def send(addr,packet):\n        if bus.writeto(addr,packet) != len(packet):\n            raise OSError(\"OLED NACK\")\n    def cmd(addr,*args):\n        send(addr,bytes((0,)+args))\n    def init():\n        for addr in (0x3c,0x3d):\n            try:\n                cmd(addr,0xae,0xd5,0x80,0xa8,63,0xd3,0,0x40,0x8d,0x14,\n                    0x20,0,0xa1,0xc8,0xda,0x12,0x81,0x50,0xd9,0xf1,\n                    0xdb,0x30,0x2e,0xa4,0xa6)\n                return addr\n            except OSError:\n                pass\n        return None\n    # Une ligne de 8 pixels par transfert pour limiter le temps de blocage.\n    packet = bytearray(129)\n    packet[0] = 0x40\n    fb = framebuf.FrameBuffer(memoryview(packet)[1:],128,8,framebuf.MONO_VLSB)\n    cache = [None]*8\n    def show(lines):\n        for i,line in enumerate(lines):\n            if cache[i] != line:\n                fb.fill(0)\n                fb.text(line[:16],0,0,1)\n                cmd(oled,0x21,0,127,0x22,i,i)\n                send(oled,packet)\n                cache[i] = line\n\n    from machine import UART\n    live = Pin(11, Pin.IN, Pin.PULL_DOWN)\n    # Sequence de fin Linux. Etapes 0=repos, 1=haut, 2=bas, 3=haut final.\n    from machine import disable_irq, enable_irq\n    sig = [0,now(),0,0]\n    passes = 0\n    def edge(pin):\n        t = now()\n        d = diff(t,sig[1])\n        sig[1] = t\n        if pin.value():\n            if sig[0]==2 and 75<=d<=145:\n                sig[3]=d\n                sig[0]=3\n            else:\n                sig[0]=1 if d>=250 else 0\n        elif sig[0]==1 and 75<=d<=145:\n            sig[2]=d\n            sig[0]=2\n        else:\n            sig[0]=0\n    live.irq(handler=edge,trigger=Pin.IRQ_RISING | Pin.IRQ_FALLING,hard=True)\n    uart = UART(0, baudrate=115200, bits=8, parity=None, stop=1,\n                tx=Pin(12), rx=Pin(13), timeout=0, rxbuf=512)\n    def frame(text):\n        raw = text.encode()\n        return raw + (\"*%02X\\n\" % (sum(raw)&255)).encode()\n\n    # Transfert local. Pas de REPL UART ni de reset a chaud.\n    import os, binascii\n    try:\n        import hashlib\n    except ImportError:\n        hashlib = None\n    transfer = None\n    deadline = None\n    press_start = None\n    def reply(msg):\n        uart.write(frame(msg))\n    def update(parts):\n        nonlocal transfer, deadline\n        op,seq = parts[:2]\n        if len(seq)!=8 or len(binascii.unhexlify(seq))!=4:\n            return\n        if op=='INFO32':\n            reply(\"STATE32,%s,%d,%d,%d,%d,%d,%d\"%(seq,live.value(),button.value(),\n                hold.value(),deadline is not None,hasattr(hashlib,'sha256'),external))\n            return\n        if op=='ARM32':\n            if (deadline is None and transfer is None and not live.value()\n                and stable==0 and not button.value() and diff(now(),changed)>250):\n                irq=disable_irq()\n                try:\n                    sig[0]=0\n                    sig[1]=now()\n                    deadline=now()\n                finally:\n                    enable_irq(irq)\n                reply('ARMED32,'+seq)\n            return\n        if op=='CANCEL32':\n            deadline=None\n            transfer=None\n            reply('OK32,'+seq)\n            return\n        if deadline is not None or not hasattr(hashlib,'sha256'):\n            return\n        if op=='BEGIN32':\n            size=int(parts[2])\n            if (press_start is None or diff(now(),press_start)<1500 or not button.value()\n                    or not 1<=size<=32768 or len(parts[3])!=64):\n                return\n            transfer=[size,parts[3],bytearray(),now()]\n        elif transfer is not None and op=='DATA32':\n            block=binascii.unhexlify(parts[3])\n            if int(parts[2])!=len(transfer[2]) or len(block)>32 or len(transfer[2])+len(block)>transfer[0]:\n                return\n            transfer[2].extend(block)\n            transfer[3]=now()\n        elif transfer is not None and op=='END32':\n            size,digest,src,_=transfer\n            transfer=None\n            if len(src)!=size or sha(src)!=digest or not src.startswith(b'# PIKVM-APP32\\n'):\n                return\n            with open('new32.tmp','wb') as f:\n                if f.write(src)!=size:\n                    return\n            os.sync()\n            with open('new32.tmp','rb') as f:\n                if sha(f.read())!=digest:\n                    return\n            os.rename('new32.tmp','next32.py')\n            os.sync()\n            reply('SAVED32,'+seq+','+digest)\n            return\n        else:\n            return\n        reply('OK32,'+seq)\n\n    data = measure = draw = last = None\n    buf = b\"\"\n    sample = button.value()\n    changed = now()\n    stable = None\n    armed = False\n    clicks = position = count = 0\n    hint = \"WAIT\"\n    confirmed = False\n    previous = \"\"\n    boot_ok()\n    while True:\n        t = now()\n        if deadline is not None and diff(t,deadline)>=120000:\n            deadline=None\n        if transfer is not None and diff(t,transfer[3])>=10000:\n            transfer=None\n        raw = button.value()\n        if raw != sample:\n            sample = raw\n            changed = t\n        if not raw:\n            press_start=None\n        elif press_start is None:\n            press_start=t\n        if sample != stable and diff(t,changed) >= 35:\n            stable = sample\n            if not stable:\n                armed = True\n            elif armed:\n                clicks += 1\n        cut=False\n        irq = disable_irq()\n        try:\n            if (sig[0]==3 and live.value() and diff(now(),sig[1])>=160\n                    and stable==0 and button.value()==0 and diff(now(),changed)>=40):\n                sig[0]=4\n                passes += 1\n                if deadline is not None and 0<=diff(now(),deadline)<120000:\n                    hold.value(0)\n                    cut=True\n        finally:\n            enable_irq(irq)\n        if cut:\n            while True:\n                wait(1000)\n        if deadline is not None and sig[0] in (1,2,3) and diff(t,sig[1])<200:\n            wait(2)\n            continue\n        delta = enc[3]\n        if delta % 4 == 0:\n            position = (-delta)//4\n        if measure is None or diff(t,measure) >= 2000:\n            measure = t\n            data = gauge()\n            if oled is None:\n                oled = init()\n                cache = [None]*8\n        if uart.any():\n            buf += uart.read(192) or b\"\"\n        while b\"\\n\" in buf:\n            line,buf = buf.split(b\"\\n\",1)\n            try:\n                payload,check = line.split(b\"*\")\n                if len(payload)>96 or len(check)!=2 or sum(payload)&255 != int(check,16):\n                    continue\n                if payload.split(b\",\",1)[0].endswith(b\"32\"):\n                    update(payload.decode().split(\",\"))\n                    continue\n                tag,seq,ip,cpu,temp,used,total,ack = payload.decode().split(\",\")\n                if tag==\"PING34\":\n                    uart.write(frame(\"PONG34,\"+seq))\n                    continue\n                if tag!=\"PING3X\" or len(seq)!=8 or len(ip)>15:\n                    continue\n                int(seq,16)\n                if not all(32<=x<=126 for x in payload):\n                    continue\n                c,h,u,m = int(cpu),int(temp),int(used),int(total)\n                if not (0<=c<=100 and -400<=h<=1500 and 0<=u<=m<=65536):\n                    continue\n                ack, hint = ack.split(\"/\") if \"/\" in ack else (ack,\"WAIT\")\n                confirmed = previous != \"\" and ack==previous\n                previous = seq\n                info = (ip,\"CPU %d%% %dC\"%(c,round(h/10)),\"RAM %d/%dM\"%(u,m))\n                if h==-400:\n                    info=(ip,'CPU %d%% --C'%c,info[2])\n                last = now()\n                count += 1\n                mv,soc = (round(data[0]*1000),round(data[1])) if data else (-1,-1)\n                uart.write(frame(\"PONG3X,%s,%d,%d,%d,%d,%d,%d\" %\n                                 (seq,mv,soc,position,clicks,int(stable==1),live.value()) + \",%d,%d,%d\"%(passes,sig[2],sig[3])))\n            except (ValueError,UnicodeError,OverflowError,OSError,IndexError,MemoryError,AttributeError):\n                pass\n        if len(buf)>128:\n            buf=b\"\"\n        if draw is None or diff(t,draw)>=120:\n            draw=t\n            online = last is not None and diff(t,last)<4000\n            status = (\"UART OK 2 SENS\" if confirmed else \"RX OK / TX ?\") if online else (\n                \"ATTENTE DU PI\" if not count else \"UART PERDU\")\n            if not online:\n                confirmed=False\n                previous=\"\"\n                last = None\n            lines = [\"PiKVM UART V3.4\",status]\n            lines += list(info) if online else [\"GP12 TX GP13 RX\",\"115200 8N1\",\"HOLD actif\"]\n            lines += [\"%.2fV  %d%%\"%(data[0],round(data[1])) if data else \"MAX indisponible\",\n                      \"EC11 %+d C%d\"%(position,clicks),\n                      \"Appui sans arret\" if stable else \"RX %d G11=%d\"%(count,live.value())]\n            lines[0]=\"PiKVM V3.4\"\n            lines[1]=\"UART OK\" if online else status\n            lines[7]={\"WAIT\":\"Relacher bouton\",\"READY\":\"Arret: tenir 3s\",\"1\":\"Arret dans 3 s\",\"2\":\"Arret dans 2 s\",\"3\":\"Arret dans 1 s\",\"GO\":\"RELACHER\",\"LOCK\":\"Arret bloque\",\"TEST\":\"TEST sans coupe\",\"NO\":\"Appui annule\"}.get(hint,\"\") if online else \"HOLD actif\"\n            if transfer is not None:\n                lines[7]=\"Transfert UART\"\n            if deadline is not None:\n                lines[7]=\"Arret Linux...\"\n            if oled is not None:\n                try:\n                    first = cache[0] is None\n                    show(lines)\n                    if first:\n                        cmd(oled,0xaf)\n                except OSError:\n                    oled=None\n            if stable:\n                rgb(0,0,24)\n            elif oled is None:\n                rgb(25,0,0)\n            elif confirmed:\n                rgb(0,14,0)\n            elif online:\n                rgb(0,14,14)\n            else:\n                rgb(25,9,0)\n        wait(5)\n".encode()}
apps["v32"]+=b"\n"
import socket
name='pikvm-bouton34.service'
unit=Path('/etc/systemd/system')/name
script=Path('/root/PiKVM_V3_4.py')
lock=Path('/run/pikvm-stop.lock')
service="""[Unit]
Description=PiKVM Portable V3.4 RP2040
After=local-fs.target kvmd.service
StartLimitIntervalSec=0
[Service]
Type=simple
ExecStart=/usr/bin/python3 -I -B -u /root/PiKVM_V3_4.py daemon
Restart=on-failure
RestartSec=10
[Install]
WantedBy=multi-user.target
"""
def ctl(*args):
    subprocess.run(['systemctl',*args,name],check=True)
def guard():
    if lock.exists():
        return 'verrou manuel'
    mounts={x.split()[1]:x.split()[3].split(',') for x in Path('/proc/mounts').read_text().splitlines()}
    for path in ['/','/boot','/var/lib/kvmd/msd']:
        if 'ro' not in mounts.get(path,[]):
            return path+' absent ou en ecriture'
    root=Path('/sys/kernel/config/usb_gadget')
    files=list(root.glob('*/functions/mass_storage.*/lun.*/file'))
    if not files:
        return 'controle du MSD indisponible'
    if any(f.read_bytes().strip() for f in files):
        return 'image MSD connectee'
    return ''
def metrics():
    ip='Hors ligne'
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            sock.connect(('192.0.2.1',9))
            ip=sock.getsockname()[0]
    except OSError:
        pass
    mem={x.split(':')[0]:int(x.split()[1])//1024 for x in Path('/proc/meminfo').read_text().splitlines()}
    cpu=list(map(int,Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
    n,idle=sum(cpu),sum(cpu[3:5])
    pn,pi=getattr(metrics,'prev',(0,0))
    metrics.prev=n,idle
    load=max(0,min(100,round(100*(1-(idle-pi)/max(1,n-pn)))))
    try:
        temp=round(int(Path('/sys/class/thermal/thermal_zone0/temp').read_text())/100)
    except (OSError,ValueError):
        temp=-400
    return ip,load,temp,mem['MemTotal']-mem['MemAvailable'],mem['MemTotal']
def version(fd):
    ask(fd,'PING34','PONG34','0',0,0,0,0,'-')
    print('RP2040 V3.4 OK')
class Gesture:
    def __init__(self):
        self.last=self.start=self.up=None
        self.ready=self.long=False
    def step(self,t,down):
        if self.last is not None and t-self.last>0.5:
            self.__init__()
        self.last=t
        if not self.ready:
            if down:
                self.up=None
            elif self.up is None:
                self.up=t
            elif t-self.up>=1:
                self.ready=True
            return 'WAIT'
        if down:
            self.up=None
            if self.start is None:
                self.start=t
            elapsed=t-self.start
            if elapsed>=10:
                self.__init__()
                return 'NO'
            if elapsed>=3:
                self.long=True
                return 'GO'
            return str(int(elapsed)+1)
        if self.long:
            if self.up is None:
                self.up=t
            if t-self.up>=0.5:
                self.__init__()
                return 'STOP'
            return 'GO'
        self.start=None
        return 'READY'
def shutdown(fd):
    os.sync()
    verify()
    require(status(fd)[:2]==[0,0],'Bouton ou GP11 actif')
    reason=guard()
    require(not reason,'Arret refuse '+reason)
    try:
        ask(fd,'ARM32','ARMED32')
        print('Arret Linux demande',flush=True)
        subprocess.run(['systemctl','poweroff'],check=True)
    except BaseException:
        ask(fd,'CANCEL32','OK32')
        raise
def monitor(fd,test):
    version(fd)
    g=Gesture()
    hint='WAIT'
    due=0
    start=time.monotonic()
    blocked=0
    while True:
        t=time.monotonic()
        if test:
            require(t-start<90,'Fin du test sans appui long')
        if t>=due:
            data=metrics()
            due=t+2
        v=list(map(int,ask(fd,'PING3X','PONG3X',*data,'-/'+hint)))
        require(len(v)==9 and v[4] in (0,1) and v[5]==0,'Trame ou GP11 inattendu')
        now=time.monotonic()
        h=g.step(now,v[4])
        if h=='STOP':
            reason=guard()
            if test:
                print('TEST OK - sans coupure. Protection MSD:',reason or 'libre')
                return
            if not reason:
                return shutdown(fd)
            print('Arret bloque',reason)
            blocked=now+4
        if now<blocked:
            h='LOCK'
            g=Gesture()
        if h!=hint and (test or h in ('GO','NO')):
            print(h,flush=True)
        hint=h
        time.sleep(0.1)
def install():
    require(not unit.exists() and not unit.is_symlink() and not script.exists() and not script.is_symlink(),'Installation deja presente')
    with port() as fd:
        verify()
        status(fd)
        version(fd)
        reason=guard()
        require(not reason,reason)
        metrics()
    data=Path(__file__).read_bytes()
    try:
        subprocess.run(['rw'],check=True)
        with script.open('xb') as f:
            f.write(data)
        with unit.open('x') as f:
            f.write(service)
        require(script.read_bytes()==data and unit.read_text()==service,'Erreur de copie')
        subprocess.run(['systemctl','daemon-reload'],check=True)
        ctl('enable')
    finally:
        os.sync()
        subprocess.run(['ro'],check=True)
    ctl('start')
    time.sleep(4)
    ctl('is-active')
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['prepare','activate','info','test','install','daemon','update','rollback'])
    parser.add_argument('file',nargs='?')
    a=parser.parse_args()
    require(os.geteuid()==0,'Lancer en root')
    if a.mode=='install':
        return install()
    if a.mode in ('rollback','update') and unit.exists():
        ctl('stop')
        if a.mode=='rollback':
            try:
                subprocess.run(['rw'],check=True)
                ctl('disable')
            finally:
                os.sync()
                subprocess.run(['ro'],check=True)
    with port() as fd:
        state=status(fd)
        if a.mode in ('prepare','rollback','update'):
            reason=guard()
            print('Protection MSD:',reason or 'libre')
            require(not reason,'Verifier le stockage avant le transfert')
            path={'prepare':'v34','rollback':'v32'}.get(a.mode,a.file)
            require(path,'Fichier APP32 requis')
            upload(fd,path,state)
            return
        verify()
        if a.mode=='activate':
            require(input('MSD ejecte, transferts termines, USB externe debranche ? Taper ARRET : ').strip()=='ARRET','Annule')
            return shutdown(fd)
        if a.mode=='info':
            version(fd)
            print('Protection MSD:',guard() or 'libre')
            return
        monitor(fd,a.mode=='test')
if __name__=='__main__':
    main()
