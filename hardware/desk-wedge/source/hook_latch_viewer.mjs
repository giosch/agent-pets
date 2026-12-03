// Rebuild the rear closure from the preceding USB-right release's model XML.
// 3MF meshes use millimetres. Assembly axes are X right, Y back, Z up.
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';

const { default: createModule } = await import(process.env.HOOK_MANIFOLD_MODULE || 'manifold-3d');
const wasm = await createModule();
wasm.setup();
const { CrossSection, Manifold, Mesh } = wasm;
const [source, destination] = process.argv.slice(2);
if (!source || !destination) throw new Error('Usage: node hook_latch_viewer.mjs base.model output-folder');

const radians = Math.PI / 180;
const sin = Math.sin(15 * radians);
const cos = Math.cos(15 * radians);
const seam = 61;
const seamGap = .35;
export const pivot = [0, 61.12, 67.94];
const releaseAngle = 30;
const unhookDrop = 2.05;
const latchTravel = 2.09;

function block(x0, x1, y0, y1, z0, z1) {
  return Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0]);
}

function xy(points, z, h) {
  return Manifold.extrude(new CrossSection([points], 'EvenOdd'), h).translate([0, 0, z]);
}

function yz(points, startX, width) {
  const transform = [0,1,0,0, 0,0,1,0, 1,0,0,0, startX,0,0,1];
  return Manifold.extrude(new CrossSection([points], 'EvenOdd'), width).transform(transform);
}

function pair(profile, x, width) {
  return [-x - width / 2, x - width / 2].map(start => yz(profile, start, width));
}

function solidsFromModel(model) {
  const objects = [...model.matchAll(/<object\b[^>]*>[\s\S]*?<\/object>/g)];
  return objects.map(([object]) => {
    const coordinates = [...object.matchAll(/<vertex x="([^"]+)" y="([^"]+)" z="([^"]+)"\s*\/>/g)];
    const faces = [...object.matchAll(/<triangle v1="([^"]+)" v2="([^"]+)" v3="([^"]+)"[^>]*\/>/g)];
    return new Manifold(new Mesh({ numProp: 3,
      vertProperties: Float32Array.from(coordinates.flatMap(([,x,y,z]) => [x,y,z]).map(Number)),
      triVerts: Uint32Array.from(faces.flatMap(([,a,b,c]) => [a,b,c]).map(Number)) }));
  });
}

function moveToAssembly(frontBed, backBed) {
  const layout = [
    { shape: frontBed.transform([1,0,0,0, 0,-sin,-cos,0, 0,cos,-sin,0, 0,0,0,1]), back: seam },
    { shape: backBed.transform([-1,0,0,0, 0,0,-1,0, 0,-1,0,0, 0,0,0,1]), back: 68 },
  ];
  return layout.map(({shape, back}) => {
    const { min, max } = shape.boundingBox();
    return shape.translate([-(max[0]+min[0])/2, back-max[1], -min[2]]);
  });
}

function baseGeometry(previousFront, previousBack) {
  const oldKeeperSockets = [-1,1].map(side => block(side > 0 ? 55.02 : -57.40,
    side > 0 ? 57.40 : -55.02, 46.8, 58.4, 62.65, 65.40));
  const oldFloorCatch = block(-10,10, 35.9,42, 2.80,3.2);
  const restoredFloor = block(-13,13, 17,61, 0,2.8);
  const front = previousFront.subtract(Manifold.union([...oldKeeperSockets, oldFloorCatch])).add(restoredFloor);

  // Keep the tested speaker cradle and all visible rear surfaces. Separate
  // the latch roots from the working cavity without crossing the outer floor.
  const backStock = block(-70,70, seam+seamGap,70, -1,70);
  const speakerRegion = block(-25,25, 27,67, 49.9,55.25);
  const latchRelief = block(-18,18, 61.34,64.35, 3.65,12.4);
  const back = previousBack.intersect(backStock.add(speakerRegion)).subtract(latchRelief);
  return [front, back];
}

function hinge() {
  // The cover bears near the outer top seam. The hook swings down through
  // the keeper's sloped front face as the bottom of the cover swings back.
  const hooks = pair([[53.45,60.0],[53.45,62.65],[54.45,63.5],[56.10,63.5],
    [56.10,63.24],[59.05,60.62],[63.45,60.62],[65.1,62.32],[67.25,62.32],
    [67.25,58.35],[63.60,58.35],[61.45,59.10],[54.72,59.10]], 37.6, 18.0);
  const keepers = pair([[56.44,63.32],[59.50,61.33],[60.15,61.33],
    [60.95,62.33],[60.95,66.65],[55.00,66.65],[55.00,65.62],[56.44,64.26]], 37.6, 19.0);
  const sideLips = [
    block(-58.03,-56.6, 57.9,65.55, 23,44),
    block(56.6,58.03, 57.9,65.55, 23,44),
  ];
  const topStops = pair([[61.17,66.87],[63.55,66.15],[64.75,67.03],
    [63.35,67.68],[61.19,67.72]], 37.0, 7.0);
  return { hooks, keepers, sideLips, topStops };
}

function bottomLatch() {
  const root = block(38.2,51.4, 50.75,61.0, 2.60,6.70);
  const tieTunnel = yz([[49.5,3.1],[61.4,3.1],[61.4,4.40],
    [60.2,5.15],[50.7,5.15],[49.5,4.40]], 43.8, 3.6);
  const locateRoot = block(38.4,51.4,59.7,61.0,6.45,8.6)
    .add(block(50.3,51.4,51.2,60.5,6.45,8.55));
  const travelStop = yz([[57.35,2.60],[60.05,2.60],[60.05,4.56],
    [58.88,4.56],[57.35,3.20]], -13.2, 26.4);
  const saddle = root.subtract(tieTunnel).add(locateRoot).translate([0,-2.2,0]);
  const mount = saddle.add(saddle.mirror([1,0,0])).add(travelStop);

  // Two long transverse arms keep the release pad level. Secure each root
  // with a 2.5 mm zip tie. Separation load bears on the saddles' rear stops.
  const rightSide = [[13.9,52.15],[17.6,52.75],[34.8,51.55],[38.5,49.15],[50.05,49.15],
    [50.05,57.18],[38.8,57.18],[35.4,57.75],[18.0,58.95],[13.8,60.65],
    [8.05,60.65],[7.25,61.5],[7.25,65.35],[6.55,66.02]];
  const plan = [...rightSide, ...rightSide.map(([x,y]) => [-x,y]).reverse()];
  const leaf = xy(plan, 6.70, 1.23);
  const tooth = yz([[58.50,7.75],[58.50,9.65],[59.27,9.65],
    [60.89,8.03],[60.56,7.75]], -12.95, 25.9);
  const tread = yz([[62.2,7.95],[66.02,7.95],[66.02,8.75],[63.15,8.75]], -6.0, 12.0);
  const core = block(-13.6,13.6,52.20,55,7.75,8.9)
    .add(block(-4.4,4.4,54.6,64.3,7.75,8.70));
  const latch = leaf.add(tooth).add(tread.translate([0,0,-.18])).add(core);

  const strikers = pair([[56.7,8.77],[57.22,8.15],[58.17,8.15],[58.17,9.92],
    [64.9,9.92],[66.85,10.80],[66.85,13.0],[64.3,13.0],
    [61.5,11.0],[57.45,10.5],[56.7,9.65]], 12.4, 6.2);
  const flare = xy([[-8.8,60.8],[8.8,60.8],[8.8,64.55],[11.5,67.25],[11.5,70],
    [-11.5,70],[-11.5,67.25],[-8.8,64.55]], 3.95, 12.05);
  const thumbWindow = flare.intersect(yz([[60.75,3.92],[70,3.92],[70,15.8],
    [67.6,15.8],[64.45,12.7],[60.75,12.7]], -11.65, 23.3));
  return { mount, latch, strikers, thumbWindow };
}

export function coverPose(shape, degrees, back = 0, down = 0) {
  return shape.translate([0,-pivot[1],-pivot[2]]).rotate([degrees,0,0])
    .translate([0,pivot[1]+back,pivot[2]-down]);
}

function checked(name, shape) {
  const status = shape.status();
  if (status !== 'NoError' || shape.isEmpty()) throw new Error(`${name}: ${status}`);
  const components = shape.decompose();
  if (components.length !== 1) throw new Error(`${name}: disconnected volumes ${components.map(p => p.volume().toFixed(5))}`);
  console.log(name, shape.volume().toFixed(2), 'mm³');
  return shape;
}

function printPose(shape) {
  const { min } = shape.boundingBox();
  return shape.translate(min.map(v => -v));
}

function printPlate(front, back, latch) {
  const first = printPose(front.transform([1,0,0,0, 0,-sin,cos,0, 0,-cos,-sin,0, 0,0,0,1]));
  const second = printPose(back.transform([-1,0,0,0, 0,0,-1,0, 0,-1,0,0, 0,0,0,1]))
    .translate([0, first.boundingBox().max[1]+9, 0]);
  const lock = printPose(latch).translate([first.boundingBox().max[0]+10, 7, 0]);
  const { max } = Manifold.compose([first, second, lock]).boundingBox();
  if (max[0]+10 > 250 || max[1]+10 > 210) throw new Error('Print plate exceeds the MK4S bed');
  return [first, second, lock].map(shape => shape.translate([(250-max[0])/2, (210-max[1])/2, 0]));
}

function modelXML(parts) {
  const meshes = parts.map(([name, shape], index) => {
    const { vertProperties, triVerts } = shape.getMesh();
    const lines = [`<object id="${index+1}" name="${name}" type="model"><mesh><vertices>`];
    for (let i=0; i<vertProperties.length; i+=3) {
      lines.push(`<vertex x="${vertProperties[i]}" y="${vertProperties[i+1]}" z="${vertProperties[i+2]}"/>`);
    }
    lines.push('</vertices><triangles>');
    for (let i=0; i<triVerts.length; i+=3) {
      lines.push(`<triangle v1="${triVerts[i]}" v2="${triVerts[i+1]}" v3="${triVerts[i+2]}"/>`);
    }
    lines.push('</triangles></mesh></object>');
    return lines.join('\n');
  });
  return `<?xml version="1.0" encoding="UTF-8"?>\n<model xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" unit="millimeter" xml:lang="en-US"><resources>${meshes.join('\n')}</resources><build>${parts.map((_,i)=>`<item objectid="${i+1}"/>`).join('')}</build></model>\n`;
}

function assertMotion(front, back, latch, hooks, keepers) {
  const flexRange = latch.intersect(block(-15.0,15.0, 50,67, 6.60,11));
  const rigidMount = latch.subtract(flexRange);
  const heldClear = flexRange.translate([0,0,-latchTravel]);
  const switchVolume = Manifold.cylinder(36, 11.5, 11.5, 48).translate([-38,40,28.0]);
  const buttonBacking = block(-53.72,-22.28, 25,55, 63.79,65.4);
  const speaker = block(-20.25,20.25, 32.55,61.05, 53.35,63.35);
  // A generous 1.3 mm strap and 3.4 mm width at each saddle's rear turn.
  // The prismatic bounds cover the straight and vertical return portions.
  const tieReturns = [-45.6,45.6].map(x => block(x-1.7,x+1.7,58.80,60.30,3.21,8.55));
  const still = Manifold.union([front, rigidMount, heldClear, switchVolume, buttonBacking, ...tieReturns]);
  const moving = back.add(speaker);
  const significant = [];

  function measure(phase, angle, backShift = 0, drop = 0) {
    const pose = coverPose(moving, angle, backShift, drop);
    if (pose.boundingBox().min[2] < -.02) throw new Error(`Cover hits the desk during ${phase}`);
    const overlap = pose.intersect(still);
    const volume = overlap.volume();
    if (volume > 0.005) significant.push({ phase, angle, backShift, drop, volume, bounds: overlap.boundingBox() });
  }
  for (let a=0; a<=releaseAngle; a+=.25) measure('Swing', a);
  for (let i=1; i<=10; i++) measure('Lower', releaseAngle, 0, i*unhookDrop/10);
  for (let y=.25; y<=42; y+=.5) measure('Withdraw', releaseAngle, y, unhookDrop);
  const closed = back.intersect(front.add(latch));
  const hookRetention = coverPose(Manifold.union(hooks), 0, 1.00).intersect(Manifold.union(keepers)).volume();
  const latchRetention = coverPose(back, 0, 1.00).intersect(latch).volume();
  const peel = Manifold.union(hooks).translate([0,-seam,-8.1]).rotate([-.75,0,0]).translate([0,seam,8.1]);
  const peelRetention = peel.intersect(Manifold.union(keepers)).volume();
  // Check strike clearance if the latch tilts slightly under an off-center press.
  for (const tilt of [-1,1]) {
    const tiltedPad = flexRange.translate([0,0,-6.70]).rotate([0,tilt,0]).translate([0,0,6.70-latchTravel]);
    for (let angle=0; angle<=5; angle+=.25) {
      if (coverPose(back,angle).intersect(tiltedPad).volume() > .005) {
        throw new Error(`Off-center release probe touches cover at ${angle}°, pad tilt ${tilt}°`);
      }
    }
  }
  console.log('Top peel resistance probe', peelRetention.toFixed(3), 'mm³ positive capture');
  console.log('Seated interference', closed.volume(), 'Upper pull interference', hookRetention, 'Lower pull interference', latchRetention);
  if (!closed.isEmpty()) console.log('Seated overlap bounds', closed.boundingBox());
  for (const issue of significant.slice(0,12)) console.log(JSON.stringify(issue));
  if (significant.length) console.log('Sweep overlaps', significant.length, 'last', JSON.stringify(significant.at(-1)));
  if (closed.volume() > .005 || significant.length || hookRetention < 8 || latchRetention < 1 || peelRetention < 7) {
    throw new Error('Closure motion or positive retention failed');
  }
}

const [oldFront, oldBack] = moveToAssembly(...solidsFromModel(readFileSync(source, 'utf8')));
console.log('Input bounds', oldFront.boundingBox(), oldBack.boundingBox());
const [frontStock, rearStock] = baseGeometry(oldFront, oldBack);
const { hooks, keepers, sideLips, topStops } = hinge();
const { mount, latch, strikers, thumbWindow } = bottomLatch();
const front = checked('Front housing', frontStock.add(Manifold.union([...keepers, mount])));
const cover = checked('Rear cover', rearStock.add(Manifold.union([...hooks, ...strikers, ...sideLips, ...topStops])).subtract(thumbWindow));
checked('Thumb latch', latch);

mkdirSync(destination, { recursive:true });
const names = ['Front housing - right USB', 'Rear cover - rigid hooks and speaker cradle', 'Replaceable bottom thumb latch'];
const describe = shapes => shapes.map((part,index) => [names[index],part]);
if (process.env.HOOK_DRAFT === '1') writeFileSync(join(destination, 'draft-assembly.model'), modelXML(describe([front,cover,latch])));
assertMotion(front, cover, latch, hooks, keepers);
writeFileSync(join(destination, 'closure-assembly.model'), modelXML(describe([front,cover,latch])));
writeFileSync(join(destination, '01-case-and-thumb-latch.model'), modelXML(describe(printPlate(front,cover,latch))));

const latchFlat = printPose(latch).translate([8,8,0]);
writeFileSync(join(destination, 'replaceable-thumb-latch.model'), modelXML([[names[2],latchFlat]]));
