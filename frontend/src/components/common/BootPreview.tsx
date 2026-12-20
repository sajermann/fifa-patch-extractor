import { OrbitControls } from '@react-three/drei'
import { Canvas } from '@react-three/fiber'
import { LoaderCircle } from 'lucide-react'
import { useEffect, useState } from 'react'
import * as THREE from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { useI18n } from '@/i18n'

type Loaded = {
  parts: THREE.BufferGeometry[]
  map: THREE.Texture
  target: [number, number, number]
}

/** The Studio's boot camera and lighting, with the source game's meshes already in meters. */
export default function BootPreview({ code, token }: { code: number; token: string }) {
  const { t } = useI18n()
  const [item, setItem] = useState<Loaded | 'failed'>()

  useEffect(() => {
    let alive = true
    const parts: THREE.BufferGeometry[] = []
    let map: THREE.Texture | undefined
    const version = encodeURIComponent(token)
    const mesh = new GLTFLoader().loadAsync(`/api/preview/mesh/shoes/${code}.glb?v=${version}`)
    const texture = new THREE.TextureLoader().loadAsync(`/api/preview/texture/shoe/${code}.png?v=${version}`)
    void Promise.allSettled([mesh, texture]).then(([model, color]) => {
      if (model.status === 'fulfilled') {
        model.value.scene.traverse((object) => {
          if (object instanceof THREE.Mesh && !parts.includes(object.geometry)) parts.push(object.geometry)
        })
      }
      if (color.status === 'fulfilled') map = color.value
      if (!alive || !map || !parts.length) {
        parts.forEach((part) => part.dispose())
        map?.dispose()
        if (alive) setItem('failed')
        return
      }

      map.flipY = false
      map.colorSpace = THREE.SRGBColorSpace
      const box = new THREE.Box3()
      for (const part of parts) {
        if (!part.getAttribute('normal')) part.computeVertexNormals()
        part.computeBoundingBox()
        if (part.boundingBox) box.union(part.boundingBox)
      }
      const target = box.getCenter(new THREE.Vector3()).toArray()
      setItem({ parts, map, target })
    })
    return () => {
      alive = false
      parts.forEach((part) => part.dispose())
      map?.dispose()
    }
  }, [code, token])

  if (item === 'failed') {
    return <div className="flex size-full items-center justify-center p-6 text-center text-sm text-muted-foreground">{t('equipment.previewFailed')}</div>
  }
  if (!item) {
    return <div className="flex size-full items-center justify-center text-muted-foreground"><LoaderCircle className="size-6 animate-spin" /></div>
  }

  const { target, map, parts } = item
  return (
    <Canvas
      flat
      dpr={[1, 2]}
      camera={{
        position: [target[0] + 0.62, target[1] + 0.22, target[2] + 0.58],
        fov: 30,
        near: 0.02,
        far: 10,
      }}
      title={t('equipment.previewControls')}
      onCreated={({ camera }) => camera.lookAt(...target)}
    >
      <hemisphereLight args={['#ffffff', '#6a6058', 1.6]} />
      <directionalLight position={[target[0] + 0.6, target[1] + 2.4, target[2] + 1.6]} intensity={2.0} />
      <directionalLight position={[target[0] - 0.9, target[1] + 1.8, target[2] + 0.8]} intensity={0.8} />
      <directionalLight position={[target[0], target[1] + 2, target[2] - 1.5]} intensity={0.8} />
      {parts.map((geometry) => (
        <mesh key={geometry.uuid} geometry={geometry}>
          <meshStandardMaterial map={map} roughness={0.55} metalness={0} side={THREE.DoubleSide} />
        </mesh>
      ))}
      <OrbitControls makeDefault target={target} minDistance={0.2} maxDistance={2.5} />
    </Canvas>
  )
}
