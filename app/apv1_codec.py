"""Pure bytes codec. NO device I/O. 0 is the legacy (disabled override) setting.
1 (0.1 mm) needs firmware R126 or newer, older ones leave it without a reply.
`wide` is the language of R132: keys 81..89 are its nine common numbers, and the byte of a key carries two bits above the point.
A common number may hold anything after power-on, so any answer to a question about it is right.
R138: a key with the ordinary Rapid Trigger has its point from 41 on, the points from 2.3 mm on again from 41 with bit 6. Key 155 answers with the number of the firmware."""
SIZE=64
HEADER=b'\x00\x36\x00\x00APV1'

def valid_point(v):return type(v) is int and 0<=v<=34
USUAL,SECOND,NAME=41,23,155
def decode(v):
    """The byte of a key: its point, its two bits, and whether it has the ordinary Rapid Trigger instead of the continuous one."""
    low=v&63
    return (low,v&0xC0,False) if low<USUAL else (low-USUAL+(SECOND if v&0x40 else 0),v&0x80,True)
def encode(point,bits,usual):
    """The other way. An ordinary key has no Adaptive Rapid Trigger, and at 0.15 mm both kinds do the same, so there is no byte for it."""
    if not usual or point>34:return point|bits
    return bits&0x80|(0x40|USUAL+point-SECOND if point>=SECOND else USUAL+point)
def valid_wide(key,v):
    if type(key) is not int or type(v) is not int:return False
    if key==NAME:return v==0
    return 0<=v<=40 if 81<=key<90 else 0<=key<81 and 0<=v<=255 and (v&63<=35 or decode(v)[2] and decode(v)[0]<=34)
def checksum(p):return (0x55-sum(p[:63]))&255

def request(op,key,value,token,wide=False):
    if type(op) is not int or op not in (0,1) or not (valid_wide(key,value) if wide else type(key) is int and 0<=key<81 and valid_point(value)) or (op==0 and value!=0) or (op==1 and key==NAME) or type(token) is not int or not 0<=token<2**32:raise ValueError('invalid request')
    p=bytearray(64);p[:8]=HEADER;p[8:11]=bytes((op,key,value));p[11:15]=token.to_bytes(4,'little');p[63]=checksum(p);return bytes(p)

def response(p,req,wide=False):
    if len(p)!=64 or len(req)!=64 or p[2]!=0xa1 or p[:2]!=req[:2] or p[3:10]!=req[3:10] or p[11:63]!=req[11:63] or p[63]!=checksum(p) or not (valid_wide(p[9],p[10]) or p[9]>80 and req[8]==0 if wide else valid_point(p[10])) or (req[8]==1 and p[10]!=req[10]):raise ValueError('reply mismatch')
    return p[10]
