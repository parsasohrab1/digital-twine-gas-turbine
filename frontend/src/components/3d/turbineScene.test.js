import * as THREE from 'three';
import {createTurbineScene, updateTurbineScene, disposeTurbine, pickComponent} from './turbineScene';
import {COMPONENTS} from '../../features/twin/turbineCatalog';

test('real mesh groups have stable IDs and explosion separates their positions',()=>{
 const {root,groups}=createTurbineScene();
 expect(Object.keys(groups)).toEqual(COMPONENTS.map(c=>c.id));
 updateTurbineScene(groups,{mode:'cutaway'});
 const assembled=groups.exhaust.position.x-groups.inlet.position.x;
 updateTurbineScene(groups,{mode:'exploded',explosion:1});
 expect(groups.exhaust.position.x-groups.inlet.position.x).toBeGreaterThan(assembled);
 expect(groups.shaft.position.y).toBeLessThan(0);
 expect(groups.bearings.position.y).toBeGreaterThan(0);
 expect(root.children.every(g=>g.children.length>0)).toBe(true);
 disposeTurbine(root);
});
test('mode, isolation and heat map operate on actual meshes, not just UI',()=>{
 const {root,groups}=createTurbineScene();
 const casing=groups.comp2.children.find(m=>m.userData.shell);
 const cutaway=groups.comp2.children.find(m=>m.userData.cutaway);
 updateTurbineScene(groups,{mode:'solid',focus:'comp2'});
 expect(casing.visible).toBe(true); expect(cutaway.visible).toBe(false); expect(groups.comp1.visible).toBe(false);
 updateTurbineScene(groups,{mode:'wireframe',selected:'comp2'});
 expect(casing.material.wireframe).toBe(true);expect(casing.material.emissiveIntensity).toBeGreaterThan(0);
 updateTurbineScene(groups,{mode:'exploded',heatMap:true,dvr:{Temperature_Out:600}});
 expect(cutaway.visible).toBe(true);expect(casing.visible).toBe(false);
 expect(casing.material.color.getHex()).not.toBe(casing.userData.baseColor);
 const combustor=groups.combustion.children[0];expect(combustor.material.color.getHex()).toBe(combustor.userData.baseColor);
 disposeTurbine(root);
});
test('raycasting selects a focused visible real mesh',()=>{
 const {root,groups}=createTurbineScene();
 updateTurbineScene(groups,{mode:'solid',focus:'inlet'});
 root.updateMatrixWorld(true);
 const camera=new THREE.PerspectiveCamera(35,1,.1,100);
 camera.position.set(-5.6,0,10);camera.lookAt(-5.6,0,0);camera.updateMatrixWorld(true);
 expect(pickComponent(new THREE.Raycaster(),camera,root,0,0)).toBe('inlet');
 disposeTurbine(root);
});
