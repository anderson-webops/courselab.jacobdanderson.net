  // Collapse each aperture strip onto the scan axis. Its phase is constant along y.
  function taperSamples(v) {
    const disk=v.structure===2, array=v.structure===1;
    const n=array?17:96, rows=disk?96:1, strips=[];
    let area=0, field=0, energy=0;
    const weight=r=>{
      const c=Math.cos(Math.PI*r);
      const window=[Math.cos(Math.PI*r/2),(1+c)/2,.54+.46*c,Math.exp(-3*r*r)][v.window??0];
      return 1-v.taper+v.taper*window;
    };
    for(let i=0;i<n;i++){
      const x=array?2*i/(n-1)-1:(2*i+1)/n-1;
      let sum=0,count=0;
      for(let j=0;j<rows;j++){
        const r=disk?Math.hypot(x,(2*j+1)/rows-1):Math.abs(x);
        if(r>1)continue;
        const w=weight(r);
        count++;sum+=w;energy+=w*w;
      }
      strips.push({x,sum,count});area+=count;field+=sum;
    }
    const power=(theta,uniform=false)=>{
      const k=Math.PI*v.width*Math.sin(theta);
      const amplitude=strips.reduce((s,p)=>s+(uniform?p.count:p.sum)*Math.cos(k*p.x),0);
      return (amplitude/(uniform?area:field))**2;
    };
    return {weight,strips,field,power,efficiency:field*field/(area*energy)};
  }
  modules.push({
    id:'aperture-phasors',group:'Antennas',title:'Aperture addition',heading:'How does weighting the aperture change the beam?',
    intro:'Compare a continuous opening, a dish and a line of weighted elements while a neighboring receiver samples the beam.',
    controls:[
      {id:'structure',label:'Antenna structure',value:0,options:[{value:0,label:'Rectangular opening'},{value:1,label:'17-element line array'},{value:2,label:'Circular dish aperture'}]},
      {id:'window',label:'Field weighting profile',value:0,options:[{value:0,label:'Cosine'},{value:1,label:'Hann'},{value:2,label:'Hamming'},{value:3,label:'Gaussian'}]},
      {id:'width',label:'Width or diameter / λ',min:1,max:12,step:.25,value:5,unit:'wavelengths'},
      {id:'theta',label:'Neighbor angle from boresight',min:-45,max:45,step:.5,value:8,unit:'°'},
      {id:'taper',label:'Taper strength',min:0,max:1,step:.05,value:0,unit:'0 = uniform, 1 = full profile'}
    ],
    render(v,U){
      const m=taperSamples(v),disk=v.structure===2,array=v.structure===1;
      const t=rad(v.theta),p=m.power(t),ref=m.power(t,true);
      let s=U.text(50,32,array?'Element field weights':disk?'Dish illumination':'Aperture illumination');
      // Brightness encodes field amplitude; the second panel gives its numerical scale.
      const cells=array?17:39;
      for(let i=0;i<cells;i++){
        const x=array?2*i/16-1:(2*i+1)/cells-1;
        for(let j=0;j<(disk?39:1);j++){
          const y=(2*j+1)/39-1,r=disk?Math.hypot(x,y):Math.abs(x);
          if(r>1)continue;
          const h=disk?4:array?22:92;
          s+='<rect x="'+(58+(x+1)*76)+'" y="'+(disk?118+y*76:118-h/2)+'" width="'+(array?6:4)+'" height="'+h+'" fill="'+U.C.a+'" opacity="'+(.10+.90*m.weight(r))+'"/>';
        }
      }
      s+=U.text(135,223,array?'17 feed channels':disk?'Circular mouth':'Rectangular mouth','middle');
      s+=U.text(291,32,'Field across the centre');
      const y=w=>190-125*w, X=x=>390+89*x;
      s+=U.line(X(-1),190,X(1),190,U.C.grid)+U.line(X(-1),65,X(1),65,U.C.b,1.5,'5 4');
      if(array){for(const a of m.strips)s+=U.line(X(a.x),190,X(a.x),y(a.sum),U.C.a,3);}
      else s+=U.path(samples(96,-1,1,x=>m.weight(Math.abs(x))).map(([x,w])=>[X(x),y(w)]),U.C.a,3);
      s+=U.text(290,80,'1','end')+U.text(290,194,'0','end')+U.text(390,223,'Edge · centre · edge','middle');
      s+=U.text(537,32,'Fields at the neighbor');
      // Combine adjacent strips for display while preserving the complex sum.
      let px=541,py=133;
      for(let i=0;i<17;i++){
        let dx=0,dy=0;
        for(const a of m.strips.slice(Math.floor(i*m.strips.length/17),Math.floor((i+1)*m.strips.length/17))){
          const phase=Math.PI*v.width*a.x*Math.sin(t);
          dx+=a.sum*Math.cos(phase);dy-=a.sum*Math.sin(phase);
        }
        const nx=px+195*dx/m.field,ny=py+195*dy/m.field;
        s+=U.arrow(px,py,nx,ny,U.C.a);px=nx;py=ny;
      }
      s+=U.arrow(541,133,px,py,U.C.b)+U.text(630,223,'Resultant = orange arrow','middle');
      const series=[{name:'Weighted',color:U.C.a,points:samples(480,-45,45,a=>db(m.power(rad(a))))},{name:'Uniform',color:U.C.b,dash:'6 4',points:samples(480,-45,45,a=>db(m.power(rad(a),true)))},{name:'Neighbor',color:U.C.d,dash:'2 4',points:[[v.theta,-50],[v.theta,0]]}];
      let lo=0,hi=Math.PI/2;
      // Locate the first half-power crossing, including array patterns with other lobes.
      for(let i=1;i<=360;i++){hi=i*Math.PI/720;if(m.power(hi)<=.5)break;lo=hi;}
      for(let i=0;i<24;i++){const mid=(lo+hi)/2;if(m.power(mid)>.5)lo=mid;else hi=mid;}
      const level=n=>n<1e-10?'null':U.fmt(10*Math.log10(n),1)+' dB';
      const ratio=ref>1e-10?p/ref:null;
      const change=ratio===null?'':Math.abs(ratio-1)<.0005?' (unchanged)':ratio>10?' ('+U.fmt(ratio,1)+'×)':(' ('+U.fmt(100*Math.abs(ratio-1),1)+'% '+(ratio<1?'lower':'higher')+')');
      return {svg:U.svg(s,'Antenna field weights, centre cut and complex addition at the neighbor',800,246)+U.plot(series,{xmin:-45,xmax:45,ymin:-50,ymax:0,xlabel:'Angle from boresight (degrees)',ylabel:'Power relative to own peak (dB)',title:'Angular response at the neighboring receiver'}),
        stats:[['Neighbor · uniform → weighted',level(ref)+' → '+level(p)+change],['Half-power beamwidth',lo===Math.PI/2?'Beyond visible cut':U.fmt(2*deg(hi),2)+'°'],['Edge field / taper efficiency',U.fmt(100*m.weight(1),0)+'% / '+U.fmt(100*m.efficiency,1)+'%']],
        equation:'F(θ) ∝ Σ wᵢ exp(jkxᵢ sin θ), &nbsp; Pₙ(θ) = |F(θ)/F(0)|²',
        note:'Each curve uses its own boresight peak. Taper efficiency gives the fraction of ideal uniform peak gain retained with equal aperture power (equal total squared weights for the array). The continuous models assume equal phase and omit spillover and blockage. Array elements are isotropic and uncoupled.',
        question:'Move the neighbor from a sidelobe into the main beam. Does the same taper still reduce the response there?'};
    },sources:[sourceGuide,sourceEarlier],checks:()=>{
      const m=(structure,taper,window=0)=>taperSamples({structure,taper,window,width:10});
      return [{name:'Uniform strip first null at sin θ = λ/a',pass:m(0,0).power(Math.asin(.1))<1e-12},{name:'Uniform disk first null near 1.22 λ/D',pass:m(2,0).power(Math.asin(.122))<1e-5},{name:'Hann array preserves coherence and gives expected efficiency',pass:Math.abs(m(1,1,1).efficiency-64/102)<1e-12&&Math.abs(m(1,1,1).power(0)-1)<1e-12}];
    }
  });
