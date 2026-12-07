from pathlib import Path
from PIL import Image,ImageDraw
root=Path(__file__).resolve().parents[1]
size=1024
image=Image.new('RGBA',(size,size));mask=Image.new('L',(size,size))
ImageDraw.Draw(mask).rounded_rectangle((32,32,992,992),radius=232,fill=255)
draw=ImageDraw.Draw(image)
for y in range(size):
    t=y/size;draw.line((0,y,size,y),fill=(int(128*(1-t)+49*t),int(185*(1-t)+100*t),int(255*(1-t)+216*t),255))
image.putalpha(mask);draw=ImageDraw.Draw(image)
draw.rounded_rectangle((192,332,832,796),radius=68,fill='#eaf3ff')
draw.rounded_rectangle((192,252,500,460),radius=52,fill='#eaf3ff')
draw.polygon([(430,252),(510,332),(510,440),(430,440)],fill='#eaf3ff')
draw.line([(512,440),(512,648)],fill='#3f7de2',width=48)
draw.line([(416,552),(512,648),(608,552)],fill='#3f7de2',width=48,joint='curve')
for x,y in [(512,440),(416,552),(512,648),(608,552)]:draw.ellipse((x-24,y-24,x+24,y+24),fill='#3f7de2')
draw.ellipse((636,596,908,868),fill='#ffffff');draw.ellipse((656,616,888,848),fill='#e4f8ee')
draw.line([(716,736),(756,780),(836,692)],fill='#2e9c79',width=28,joint='curve')
image.resize((256,256),Image.Resampling.LANCZOS).save(root/'assets/icon.png')
image.save(root/'assets/icon.ico',sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
