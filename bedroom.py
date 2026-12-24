"""Parametric, front-facing bedroom blockout in metres."""
def bedroom(width=1.8,wall=(.42,.32,.24),fabric=(.72,.66,.55),lens=40):
    from math import pi
    objects=[]
    mats={'Plaster':[wall,.7,3,0],'Upholstery':[fabric,.9,90,0],'Cotton':[[.84,.8,.72],.86,160,0],'Walnut':[[.19,.093,.042],.46,7,0],'Metal':[[.14,.08,.035],.23,0,0],'Bulb':[[1,.66,.33],.5,0,6],'Accent':[[.18,.23,.19],.9,80,0]}
    def box(name,center,size,mat,r=.012,rot=(0,0,0),shape='box'):
        objects.append([name,shape,center,size,mat,r,rot])
    box('Floor',[0,-2,-.05],[6,6,.1],'Walnut')
    box('Feature wall',[0,.1,1.52],[6,.2,3.04],'Plaster')
    box('Rug',[0,-1.46,.014],[width+1.25,2.65,.028],'Upholstery')
    box('Frame',[0,-1.16,.19],[width+.11,2.13,.3],'Walnut',.05)
    box('Mattress',[0,-1.16,.44],[width,2.06,.24],'Cotton',.09)
    box('Duvet',[0,-1.51,.585],[width+.085,1.49,.155],'Upholstery',.072)
    box('Runner',[0,-1.905,.674],[width+.125,.46,.052],'Accent',.024)
    for i in range(7):
        box('Headboard',[(i-3)*(width+.34)/7,-.087,.855],[(width+.34)/7-.006,.15,1.33],'Upholstery',.059)
    for side in [-1,1]:
        x=side*(width/2+.45)
        for i in range(16):
            box('Fluting',[x+(i-7.5)*.045,-.022,1.41],[.03,.045,2.82],'Walnut',.01)
        box('Bedside chest',[x,-.305,.305],[.59,.5,.49],'Walnut',.026)
        for i in [0,1]:
            box('Drawer',[x,-.564,.195+i*.224],[.55,.028,.21],'Plaster')
            box('Handle',[x,-.594,.195+i*.224],[.14,.03,.018],'Metal',.006)
        box('Pillow',[side*width/4,-.406,.766],[width*.455,.277,.485],'Cotton',.129,(-.36,0,0))
        box('Cushion',[side*width*.206,-.606,.732],[width*.345,.207,.335],'Accent',.096,(-.18,0,0))
        box('Pendant wire',[x,-.29,2.215],[.009,.009,1.61],'Metal',0,shape='cyl')
        box('Globe',[x,-.29,1.31],[.22]*3,'Bulb',0,shape='ball')
    lights=[['Window',[-2.6,-2.3,2.35],[0,-1,.63],[2,2],200,[1,.94,.86]],['Bounce',[2,-3,2],[0,-.5,1],[2,2],80,[1,.82,.63]]]
    for side in [-1,1]:
        x=side*(width/2+.45)
        lights.append(['Reading light',[x,-.29,1.18],[x,-.26,.5],[.17,.17],12,[1,.56,.23]])
    return dict(materials=mats,objects=objects,lights=lights,camera=[[0,-5.65,1.33],[0,-.4,1.33],lens,-.062],resolution=[900,650],samples=12)
