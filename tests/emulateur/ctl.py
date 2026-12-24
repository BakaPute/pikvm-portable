import socket,json,time
from PIL import Image
class Ctl:
    def __init__(s,port=7001):
        s.s=socket.create_connection(('127.0.0.1',port));s.f=s.s.makefile('r')
    def __call__(s,**k): s.s.sendall((json.dumps(k)+'\n').encode());s.last=json.loads(s.f.readline());return s.last
    def shot(s,path=None,scale=4):
        r=s();b=bytes.fromhex(r['ram']);im=Image.new('L',(128,64))
        for y in range(64):
            for x in range(128):
                if b[y//8*128+x]>>(y%8)&1: im.putpixel((x,y),255)
        if path: im.resize((128*scale,64*scale),0).save(path)
        return im
    def wait(s,ms):
        t=s()['ms']+ms
        while s()['ms']<t: time.sleep(.01)
