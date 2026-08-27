"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

import type { OrbitTracks } from "@/lib/types";

/** Scene units are thousands of kilometres, so Earth has a radius of ~6.4. */
const KM_PER_UNIT = 1000;
const EARTH_RADIUS_KM = 6371;

const PRIMARY_COLOUR = 0x38bdf8;
const SECONDARY_COLOUR = 0xfb923c;

/**
 * Three.js view of the two osculating orbits and the conjunction point.
 *
 * The orbit paths come from the backend, which samples the conic section
 * analytically rather than numerically propagating - so what is drawn here is
 * the same geometry the probability was computed from.
 */
export function OrbitViewer({ tracks, height = 420 }: { tracks: OrbitTracks; height?: number }) {
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const width = container.clientWidth || 640;
    const scene = new THREE.Scene();

    const camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 5000);
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    container.appendChild(renderer.domElement);

    // Everything created below is tracked so it can be disposed on unmount;
    // WebGL resources are not garbage collected with the JS objects.
    const disposables: { dispose: () => void }[] = [];

    const track = <T extends { dispose: () => void }>(resource: T): T => {
      disposables.push(resource);
      return resource;
    };

    // -- Earth -------------------------------------------------------------
    const earthRadius = EARTH_RADIUS_KM / KM_PER_UNIT;
    const earthGeometry = track(new THREE.SphereGeometry(earthRadius, 48, 32));
    const earthMaterial = track(
      new THREE.MeshPhongMaterial({
        color: 0x0d2440,
        emissive: 0x06121f,
        shininess: 12,
        transparent: true,
        opacity: 0.95,
      }),
    );
    scene.add(new THREE.Mesh(earthGeometry, earthMaterial));

    const gridGeometry = track(new THREE.SphereGeometry(earthRadius * 1.002, 24, 16));
    const gridMaterial = track(
      new THREE.MeshBasicMaterial({ color: 0x2a4a6d, wireframe: true, transparent: true, opacity: 0.35 }),
    );
    scene.add(new THREE.Mesh(gridGeometry, gridMaterial));

    // Equatorial reference ring: without it, inclination is impossible to read.
    const equatorGeometry = track(new THREE.RingGeometry(earthRadius * 1.01, earthRadius * 1.015, 96));
    const equatorMaterial = track(
      new THREE.MeshBasicMaterial({
        color: 0x38bdf8,
        side: THREE.DoubleSide,
        transparent: true,
        opacity: 0.22,
      }),
    );
    const equator = new THREE.Mesh(equatorGeometry, equatorMaterial);
    equator.rotation.x = Math.PI / 2;
    scene.add(equator);

    // -- Lighting ----------------------------------------------------------
    scene.add(new THREE.AmbientLight(0xffffff, 0.55));
    const sun = new THREE.DirectionalLight(0xffffff, 1.1);
    sun.position.set(5, 3, 5);
    scene.add(sun);

    // -- Orbits ------------------------------------------------------------
    const toVector = (point: number[]) =>
      new THREE.Vector3(point[0] / KM_PER_UNIT, point[2] / KM_PER_UNIT, -point[1] / KM_PER_UNIT);

    let maxRadius = earthRadius;

    const addOrbit = (points: number[][], colour: number) => {
      if (!points?.length) return;
      const vectors = points.map(toVector);
      vectors.push(vectors[0]); // Close the loop.

      for (const vector of vectors) maxRadius = Math.max(maxRadius, vector.length());

      const geometry = track(new THREE.BufferGeometry().setFromPoints(vectors));
      const material = track(
        new THREE.LineBasicMaterial({ color: colour, transparent: true, opacity: 0.85 }),
      );
      scene.add(new THREE.Line(geometry, material));
    };

    const addMarker = (position: number[], colour: number) => {
      if (!position?.length) return;
      const geometry = track(new THREE.SphereGeometry(maxRadius * 0.018, 16, 12));
      const material = track(new THREE.MeshBasicMaterial({ color: colour }));
      const marker = new THREE.Mesh(geometry, material);
      marker.position.copy(toVector(position));
      scene.add(marker);

      // A translucent halo makes the marker findable against the orbit lines.
      const haloGeometry = track(new THREE.SphereGeometry(maxRadius * 0.045, 16, 12));
      const haloMaterial = track(
        new THREE.MeshBasicMaterial({ color: colour, transparent: true, opacity: 0.18 }),
      );
      const halo = new THREE.Mesh(haloGeometry, haloMaterial);
      halo.position.copy(marker.position);
      scene.add(halo);
    };

    addOrbit(tracks.primary, PRIMARY_COLOUR);
    addOrbit(tracks.secondary, SECONDARY_COLOUR);
    addMarker(tracks.primary_position_km, PRIMARY_COLOUR);
    addMarker(tracks.secondary_position_km, SECONDARY_COLOUR);

    // -- Camera & controls -------------------------------------------------
    const distance = maxRadius * 2.6;
    camera.position.set(distance * 0.75, distance * 0.5, distance * 0.75);
    camera.lookAt(0, 0, 0);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.rotateSpeed = 0.5;
    controls.minDistance = earthRadius * 1.3;
    controls.maxDistance = maxRadius * 8;
    controls.autoRotate = true;
    controls.autoRotateSpeed = 0.35;

    // -- Render loop -------------------------------------------------------
    let frameId = 0;
    const renderFrame = () => {
      frameId = requestAnimationFrame(renderFrame);
      controls.update();
      renderer.render(scene, camera);
    };
    renderFrame();

    // Pause the loop when the canvas is off-screen; an idle 3D view has no
    // business holding the GPU.
    const visibility = new IntersectionObserver(
      ([entry]) => {
        controls.autoRotate = entry.isIntersecting;
      },
      { threshold: 0.05 },
    );
    visibility.observe(container);

    const resize = new ResizeObserver(() => {
      const nextWidth = container.clientWidth || width;
      camera.aspect = nextWidth / height;
      camera.updateProjectionMatrix();
      renderer.setSize(nextWidth, height);
    });
    resize.observe(container);

    return () => {
      cancelAnimationFrame(frameId);
      resize.disconnect();
      visibility.disconnect();
      controls.dispose();
      for (const resource of disposables) resource.dispose();
      renderer.dispose();
      if (renderer.domElement.parentNode === container) {
        container.removeChild(renderer.domElement);
      }
    };
  }, [tracks, height]);

  return (
    <div className="relative">
      <div ref={containerRef} style={{ height }} className="w-full overflow-hidden rounded-lg" />
      <div className="pointer-events-none absolute bottom-3 left-3 space-y-1 text-[11px]">
        <p className="flex items-center gap-2 text-muted">
          <span className="h-2 w-2 rounded-full" style={{ backgroundColor: "#38bdf8" }} />
          {tracks.primary_name ?? "Primary"}
        </p>
        <p className="flex items-center gap-2 text-muted">
          <span className="h-2 w-2 rounded-full" style={{ backgroundColor: "#fb923c" }} />
          {tracks.secondary_name ?? "Secondary"}
        </p>
      </div>
      <p className="pointer-events-none absolute bottom-3 right-3 text-[11px] text-muted">
        drag to orbit · scroll to zoom
      </p>
    </div>
  );
}

export default OrbitViewer;
