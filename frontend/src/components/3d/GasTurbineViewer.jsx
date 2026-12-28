// Real 3D WebGL scene with projected labels, ray picking and axial separation.
import React, {useEffect, useRef, useState} from 'react';
import * as THREE from 'three';
import {Box, Button, IconButton, Tooltip, Typography, Stack} from '@mui/material';
import {PlayArrow, Pause, ZoomIn, ZoomOut, Refresh, Download} from '@mui/icons-material';
import {createTurbineScene, updateTurbineScene, disposeTurbine, pickComponent} from './turbineScene';
import {COMPONENTS} from '../../features/twin/turbineCatalog';

export default function GasTurbineViewer({onComponentSelect, selectedComponent, viewMode='exploded', explosion=.65, componentFocus='all', showHeatMap=false, showLabels=true, dvr=null, resetKey=0}) {
  const canvas = useRef(null), host = useRef(null), engine = useRef(null), labelRefs = useRef({});
  const shortNames = {inlet:'IGV',comp1:'Compressor 1',comp2:'Compressor 2',combustion:'Combustor',turbine1:'Gas generator',turbine2:'Power turbine',exhaust:'Exhaust',shaft:'Twin shafts',bearings:'Bearings'};
  const [rotating, setRotating] = useState(false), [available, setAvailable] = useState(true);
  const cameraState = useRef({yaw:.24, pitch:.27, zoom:1});
  const animateRef = useRef(false), drag = useRef(null), redraw = useRef(()=>{});
  const controls = useRef({});
  controls.current = {viewMode, explosion, componentFocus, selectedComponent, showHeatMap, showLabels, dvr};
  animateRef.current = rotating;

  useEffect(() => {
    if (!canvas.current) return;
    let renderer;
    try {
      // Avoid noisy jsdom WebGL errors, but always show a meaningful failure state.
      if (!window.WebGL2RenderingContext) throw new Error('WebGL2 unavailable');
      renderer = new THREE.WebGLRenderer({canvas:canvas.current, antialias:true, alpha:false});
    } catch {
      setAvailable(false);
      return;
    }
    setAvailable(true);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setClearColor('#101d29');
    const scene = new THREE.Scene();
    scene.add(new THREE.HemisphereLight('#e1f4ff','#405668',2.6));
    const key = new THREE.DirectionalLight('#fff4e5',3);
    key.position.set(-4,9,5); scene.add(key);
    const rim = new THREE.DirectionalLight('#6bc8ff',2.5);
    rim.position.set(5,2,-6); scene.add(rim);
    const {root, groups} = createTurbineScene();
    scene.add(root);
    const camera = new THREE.PerspectiveCamera(34,1,.1,100);
    const raycaster = new THREE.Raycaster();
    engine.current = {root, groups, camera, raycaster};
    let raf = 0;
    let lastFrame = 0;
    const draw = (time=0) => {
      if (!host.current) return;
      const {width,height} = host.current.getBoundingClientRect();
      if (!width || !height) return;
      renderer.setSize(width,height,false);
      camera.aspect = width / height;
      const {yaw,pitch,zoom} = cameraState.current;
      const distance = Math.max(16.7, 37 / Math.max(camera.aspect,.55)) / zoom;
      camera.position.set(distance*Math.sin(yaw)*Math.cos(pitch),distance*Math.sin(pitch),distance*Math.cos(yaw)*Math.cos(pitch));
      camera.lookAt(0,0,0); camera.updateProjectionMatrix();
      renderer.render(scene,camera);
      COMPONENTS.forEach((part,index) => {
        const label = labelRefs.current[part.id], g = groups[part.id];
        if (!label) return;
        const pos = g.position.clone().add(new THREE.Vector3(0,part.id==='shaft' ? -.4 : part.id==='bearings' ? 1.65 : 1.55 + (index%2)*.65,0)).project(camera);
        label.style.display = controls.current.showLabels && g.visible && Math.abs(pos.x)<1 && Math.abs(pos.y)<1 && Math.abs(pos.z)<1 ? 'block':'none';
        label.style.left = ((pos.x+1)*50)+'%';
        label.style.top = ((1-pos.y)*50)+'%';
      });
      lastFrame = time;
    };
    redraw.current = () => {
      const c = controls.current;
      updateTurbineScene(groups,{mode:c.viewMode,explosion:c.explosion,focus:c.componentFocus,selected:c.selectedComponent,heatMap:c.showHeatMap,dvr:c.dvr});
      draw(lastFrame);
    };
    const frame = time => {
      if (animateRef.current) {
        cameraState.current.yaw += .004;
        draw(time);
      }
      raf = requestAnimationFrame(frame);
    };
    const resize = () => redraw.current();
    const observer = typeof ResizeObserver === 'function' ? new ResizeObserver(resize) : null;
    observer?.observe(host.current);
    window.addEventListener('resize',resize);
    redraw.current(); raf = requestAnimationFrame(frame);
    return () => {
      cancelAnimationFrame(raf); observer?.disconnect(); window.removeEventListener('resize',resize);
      disposeTurbine(root); renderer.dispose(); engine.current=null; redraw.current=()=>{};
    };
  }, []);

  useEffect(()=>redraw.current(),[viewMode,explosion,componentFocus,selectedComponent,showHeatMap,showLabels,dvr]);
  const reset=()=>{cameraState.current={yaw:.24,pitch:.27,zoom:1}; setRotating(false); redraw.current();};
  useEffect(()=>{reset();},[resetKey]);
  const zoomBy = factor => {cameraState.current.zoom = THREE.MathUtils.clamp(cameraState.current.zoom*factor,.52,2.5); redraw.current();};
  const onDown = e => {drag.current={x:e.clientX,y:e.clientY,moved:false}; e.currentTarget.setPointerCapture?.(e.pointerId);};
  const onMove = e => {
    const p=drag.current; if (!p) return;
    const dx=e.clientX-p.x, dy=e.clientY-p.y;
    if (Math.abs(dx)+Math.abs(dy)>3) p.moved=true;
    cameraState.current.yaw-=dx*.007; cameraState.current.pitch=THREE.MathUtils.clamp(cameraState.current.pitch+dy*.007,-1.25,1.25);
    p.x=e.clientX; p.y=e.clientY; redraw.current();
  };
  const onUp = e => {
    const p=drag.current; drag.current=null;
    if (p?.moved || !engine.current) return;
    const rect=canvas.current.getBoundingClientRect(), {root,camera,raycaster}=engine.current;
    const id=pickComponent(raycaster,camera,root,(e.clientX-rect.left)/rect.width*2-1,1-(e.clientY-rect.top)/rect.height*2);
    if(id) onComponentSelect?.(id);
  };
  const exportScene = () => {
    if (!engine.current) return;
    const blob = new Blob([JSON.stringify(engine.current.root.toJSON())],{type:'application/json'});
    const url=URL.createObjectURL(blob), a=document.createElement('a'); a.href=url; a.download='sgt400-schematic-scene.json'; a.click(); setTimeout(()=>URL.revokeObjectURL(url),1000);
  };
  return <Box sx={{height:'100%', minHeight:340, display:'flex', flexDirection:'column', color:'#e8f5fc', background:'#101d29'}}>
    <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{px:2,py:1,borderBottom:'1px solid #314654'}}>
      <Box><Typography fontWeight={700}>SGT-400 · Twin-shaft assembly</Typography><Typography variant="caption" sx={{color:'#a7bbc7'}}>Illustrative geometry · not OEM CAD</Typography></Box>
      <Typography variant="caption" sx={{color:'#7dd3e8'}}>{viewMode.toUpperCase()}</Typography>
    </Stack>
    <Box ref={host} sx={{position:'relative',flex:1,minHeight:250,overflow:'hidden'}}>
      <canvas aria-label="Interactive gas turbine 3D scene" ref={canvas} onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onPointerCancel={()=>{drag.current=null;}} onWheel={e=>zoomBy(e.deltaY>0?.9:1.1)} style={{width:'100%',height:'100%',display:available?'block':'none',touchAction:'none',cursor:'grab'}}/>
      {!available && <Box sx={{p:3}}><Typography>WebGL 2 is not available. Select a component below to inspect its data.</Typography></Box>}
      {available && COMPONENTS.map(part=><button key={part.id} aria-label={part.name} title={part.name} ref={el=>{labelRefs.current[part.id]=el;}} onClick={()=>onComponentSelect?.(part.id)} style={{display:'none',position:'absolute',transform:'translate(-50%,-100%)',maxWidth:128,background:selectedComponent===part.id?'#12566f':'#172f40ee',color:'#e3f4fc',fontSize:10,lineHeight:1.2,border:'1px solid #55758b',padding:'4px 6px',borderRadius:4,cursor:'pointer'}}>{shortNames[part.id]}</button>)}
    </Box>
    <Stack direction="row" spacing={.5} sx={{px:1,py:.5,alignItems:'center',borderTop:'1px solid #314654',flexWrap:'wrap'}}>
      <Tooltip title={rotating?'Pause Rotation':'Start Rotation'}><IconButton aria-label={rotating?'Pause Rotation':'Start Rotation'} onClick={()=>setRotating(v=>!v)}>{rotating?<Pause/>:<PlayArrow/>}</IconButton></Tooltip>
      <Tooltip title="Zoom In"><IconButton aria-label="Zoom In" onClick={()=>zoomBy(1.2)}><ZoomIn/></IconButton></Tooltip>
      <Tooltip title="Zoom Out"><IconButton aria-label="Zoom Out" onClick={()=>zoomBy(1/1.2)}><ZoomOut/></IconButton></Tooltip>
      <Tooltip title="Reset View"><IconButton aria-label="Reset View" onClick={reset}><Refresh/></IconButton></Tooltip>
      <Button size="small" startIcon={<Download/>} disabled={!available} onClick={exportScene}>Export scene</Button>
      <Typography variant="caption" sx={{ml:'auto',color:'#a7bbc7',px:1}}>Drag to orbit · scroll to zoom · click a part</Typography>
    </Stack>
  </Box>;
}
