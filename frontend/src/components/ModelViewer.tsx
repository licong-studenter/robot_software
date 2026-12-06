import { Bounds, ContactShadows, Grid, OrbitControls, useBounds } from '@react-three/drei';
import { Canvas, useThree } from '@react-three/fiber';
import { useEffect, useMemo, useState } from 'react';
import * as THREE from 'three';
import { ColladaLoader } from 'three/examples/jsm/loaders/ColladaLoader.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { OBJLoader } from 'three/examples/jsm/loaders/OBJLoader.js';
import { STLLoader } from 'three/examples/jsm/loaders/STLLoader.js';
import URDFLoader from 'urdf-loader';
import type { ModelPreview } from '../types';

function loadMesh(
  path: string,
  manager: THREE.LoadingManager,
  material: THREE.Material | undefined,
  done: (mesh: THREE.Object3D | null, error?: Error) => void,
) {
  if (/\.(glb|gltf)$/i.test(path)) {
    new GLTFLoader(manager).load(
      path,
      (gltf) => done(gltf.scene),
      undefined,
      (error) => done(null, error instanceof Error ? error : new Error(String(error))),
    );
  } else if (/\.stl$/i.test(path)) {
    new STLLoader(manager).load(
      path,
      (geometry) => done(new THREE.Mesh(geometry, material || new THREE.MeshPhongMaterial())),
      undefined,
      (error) => done(null, error instanceof Error ? error : new Error(String(error))),
    );
  } else if (/\.dae$/i.test(path)) {
    new ColladaLoader(manager).load(
      path,
      (collada) => done(collada?.scene ?? null),
      undefined,
      (error) => done(null, error instanceof Error ? error : new Error(String(error))),
    );
  } else if (/\.obj$/i.test(path)) {
    new OBJLoader(manager).load(
      path,
      (object) => {
        if (material) {
          object.traverse((child) => {
            if ((child as THREE.Mesh).isMesh) (child as THREE.Mesh).material = material;
          });
        }
        done(object);
      },
      undefined,
      (error) => done(null, error instanceof Error ? error : new Error(String(error))),
    );
  } else {
    done(null, new Error(`No Three.js mesh loader for ${path}`));
  }
}

function RobotScene({ preview, onRobot }: { preview: ModelPreview; onRobot: (robot: any) => void }) {
  const { scene } = useThree();
  const robot = useMemo(() => {
    const loader = new URDFLoader();
    loader.packages = preview.packageMap;
    loader.loadMeshCb = loadMesh;
    const parsed = loader.parse(preview.urdf);
    parsed.rotation.x = -Math.PI / 2;
    parsed.traverse((child: any) => {
      if (child.isMesh) {
        child.castShadow = true;
        child.receiveShadow = true;
      }
    });
    return parsed;
  }, [preview]);

  useEffect(() => {
    onRobot(robot);
    return () => {
      scene.remove(robot);
    };
  }, [onRobot, robot, scene]);

  return <primitive object={robot} />;
}

function AutoFit({ trigger }: { trigger: unknown }) {
  const bounds = useBounds();
  useEffect(() => {
    const first = window.setTimeout(() => bounds.refresh().fit(), 1200);
    const second = window.setTimeout(() => bounds.refresh().fit(), 3200);
    return () => {
      window.clearTimeout(first);
      window.clearTimeout(second);
    };
  }, [bounds, trigger]);
  return null;
}

export function ModelViewer({ preview }: { preview: ModelPreview }) {
  const [robot, setRobot] = useState<any>(null);
  const [jointValues, setJointValues] = useState<Record<string, number>>({});

  useEffect(() => {
    if (!robot?.joints) {
      setJointValues({});
      return;
    }
    const values: Record<string, number> = {};
    for (const [name, joint] of Object.entries<any>(robot.joints)) {
      if (joint.jointType !== 'fixed') values[name] = 0;
    }
    setJointValues(values);
  }, [robot]);

  const movableJoints = Object.entries<any>(robot?.joints ?? {}).filter(([, joint]) => joint.jointType !== 'fixed');

  const updateJoint = (name: string, value: number) => {
    setJointValues((current) => ({ ...current, [name]: value }));
    robot?.setJointValue?.(name, value);
  };

  return (
    <div className="model-viewer">
      <div className="model-canvas">
        <Canvas
          shadows
          dpr={[1, 1.5]}
          camera={{ position: [2.4, 2.2, 2.4], fov: 38 }}
          gl={{ antialias: true, alpha: true }}
        >
          <hemisphereLight args={['#FFFFFF', '#9FB3C8', 1.5]} />
          <ambientLight intensity={1.35} />
          <directionalLight position={[4, 6, 4]} intensity={2.15} castShadow />
          <directionalLight position={[-4, 2, -4]} intensity={0.9} color="#8FCBFF" />
          <Grid
            args={[20, 20]}
            cellSize={0.1}
            cellThickness={0.4}
            cellColor="#D6E1EB"
            sectionSize={1}
            sectionThickness={0.8}
            sectionColor="#AFC1D2"
            fadeDistance={12}
            infiniteGrid
          />
          <Bounds clip observe margin={1.35}>
            <RobotScene preview={preview} onRobot={setRobot} />
            <AutoFit trigger={preview} />
          </Bounds>
          <ContactShadows position={[0, -0.01, 0]} opacity={0.24} scale={8} blur={2.6} far={4} />
          <OrbitControls makeDefault enableDamping dampingFactor={0.08} />
          <axesHelper args={[0.45]} />
        </Canvas>
        <div className="model-viewer-hint">拖动旋转 · 滚轮缩放 · 右键平移</div>
      </div>
      <div className="joint-panel">
        <div className="joint-panel-title">关节控制</div>
        {movableJoints.length === 0 && <div className="joint-empty">该变体没有可动关节</div>}
        {movableJoints.map(([name, joint]) => {
          const lower = Number.isFinite(joint.limit?.lower) ? joint.limit.lower : -Math.PI;
          const upper = Number.isFinite(joint.limit?.upper) ? joint.limit.upper : Math.PI;
          return (
            <label className="joint-control" key={name}>
              <span title={name}>{name}</span>
              <input
                type="range"
                min={lower}
                max={upper}
                step={(upper - lower) / 200 || 0.01}
                value={jointValues[name] ?? 0}
                onChange={(event) => updateJoint(name, Number(event.target.value))}
              />
              <strong>{(jointValues[name] ?? 0).toFixed(2)}</strong>
            </label>
          );
        })}
      </div>
    </div>
  );
}
