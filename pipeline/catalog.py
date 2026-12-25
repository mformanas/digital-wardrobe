import json, sys
from PIL import Image, ImageDraw, ImageFont
OUT=sys.argv[1]
proc=json.load(open(f'{OUT}/_processing.json'))
cat=[
 dict(id='hoodie',name='Yosemite National Park hoodie',type='Hoodie (pullover)',color='Mustard / ochre',brand='Not visible',details='Navy arched "YOSEMITE NATIONAL PARK" print, navy hood lining, navy drawcords, kangaroo pocket, ribbed cuffs and hem',material_guess='Cotton-blend fleece (brushed)',sources=['IMG_4908 (front)','IMG_4909 (back)']),
 dict(id='tee-purple',name='Uniqlo U crew-neck tee',type='T-shirt (short sleeve)',color='Dusty plum / mauve',brand='Uniqlo U (neck label)',details='Boxy fit, dropped shoulders, ribbed crew neck',material_guess='Heavyweight cotton jersey',sources=['IMG_4910 (front)','IMG_4911 (back)']),
 dict(id='tee-black',name='Black crew-neck tee',type='T-shirt (short sleeve)',color='Black / washed charcoal',brand='Label not readable in photo',details='Boxy fit, dropped shoulders, side hem vents',material_guess='Heavyweight cotton jersey',sources=['IMG_4912 (front)','IMG_4913 (back)']),
 dict(id='jeans',name="Levi's Extra Baggy carpenter jeans",type='Jeans (carpenter)',color='Mid-blue with white pinstripe',brand="Levi's (back patch, 'Extra Baggy', size looks like 33 x 30)",details='Hammer loop, utility pocket on right leg, wide straight leg',material_guess='Cotton denim (hickory-style stripe)',sources=['IMG_4914 (front)','IMG_4915 (back)']),
 dict(id='jacket',name='Brown zip-up collared jacket',type='Jacket (Harrington / blouson)',color='Tobacco brown',brand='BR monogram label (likely Banana Republic), size M',details='Point collar, full front zip, welt pockets, elasticated cuffs and hem, back yoke seam',material_guess='Textured knit / twill cotton blend',sources=['IMG_4916 (front)','IMG_4917 (back)']),
]
for c in cat:
    for side in ('front','back'):
        c[f'{side}_png']=f"{c['id']}_{side}.png"; c[f'{side}_white']=f"{c['id']}_{side}_white.jpg"
        c[f'{side}_avg_color']=proc[f"{c['id']}_{side}"]['median_rgb']
json.dump(cat,open(f'{OUT}/catalog.json','w'),indent=2)
import csv
with open(f'{OUT}/catalog.csv','w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=['id','name','type','color','brand','details','material_guess','front_avg_color','back_avg_color','front_png','back_png'],extrasaction='ignore')
    w.writeheader(); [w.writerow(c) for c in cat]
# contact sheet
F=lambda s,b=False: ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf'%('-Bold' if b else ''),s)
T=560; pad=40; rows=len(cat)
W=pad+2*(T+pad)+620; H=140+rows*(T+pad)
im=Image.new('RGB',(W,H),(246,245,242)); d=ImageDraw.Draw(im)
d.text((pad,40),'Digital wardrobe: catalog, first 5 pieces',font=F(44,True),fill=(30,30,30))
for r,c in enumerate(cat):
    y=140+r*(T+pad)
    for k,side in enumerate(('front','back')):
        t=Image.open(f"{OUT}/{c['id']}_{side}.png"); t=t.resize((T,T),Image.LANCZOS)
        x=pad+k*(T+pad); d.rounded_rectangle([x,y,x+T,y+T],18,fill=(255,255,255))
        im.paste(t,(x,y),t); d.text((x+16,y+12),side.upper(),font=F(20,True),fill=(150,150,150))
    x=pad+2*(T+pad); yy=y+20
    d.text((x,yy),c['name'],font=F(28,True),fill=(25,25,25)); yy+=50
    for lab in ('type','color','brand','material_guess'):
        txt=c[lab]; d.text((x,yy),{'material_guess':'material (est.)'}.get(lab,lab).upper(),font=F(16,True),fill=(140,140,140)); yy+=22
        # wrap
        words=txt.split(); line=''
        for wd in words:
            if d.textlength(line+' '+wd,font=F(22))>580: d.text((x,yy),line.strip(),font=F(22),fill=(40,40,40)); yy+=30; line=''
            line+=' '+wd
        d.text((x,yy),line.strip(),font=F(22),fill=(40,40,40)); yy+=40
    d.rounded_rectangle([x,yy,x+60,yy+40],8,fill=c['front_avg_color']); d.text((x+75,yy+8),c['front_avg_color'],font=F(20),fill=(90,90,90))
im.save(f'{OUT}/catalog_sheet.jpg',quality=90); print(im.size)
