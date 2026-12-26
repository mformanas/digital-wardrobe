var kt = Object.defineProperty;
var Dt = (t, a, u) => a in t ? kt(t, a, { enumerable: !0, configurable: !0, writable: !0, value: u }) : t[a] = u;
var dt = (t, a, u) => Dt(t, typeof a != "symbol" ? a + "" : a, u);
import { Vector3 as I, BufferAttribute as pt, Matrix4 as qt, DoubleSide as Ct, Scene as Et } from "three";
import { uniform as T, instancedArray as z, objectWorldMatrix as Rt, computeSkinning as Bt, storage as Lt, Fn as N, If as w, instanceIndex as p, Return as O, vec3 as bt, mix as Yt, select as et, uint as gt, bitcast as ft, Loop as ht, triNoise3D as $t, time as jt, float as Xt, attribute as xt, cross as Zt, transformNormalToView as Gt, frontFacing as Ot } from "three/tsl";
import { StorageInstancedBufferAttribute as _t, MeshPhysicalNodeMaterial as Ht } from "three/webgpu";
const X = new I();
function Jt(t, a = "color") {
  const u = t.geometry, n = u.attributes.position, d = u.getAttribute(a), g = n.count, l = /* @__PURE__ */ new Map(), A = /* @__PURE__ */ new Map(), f = new Uint32Array(g), _ = [], q = [], C = [];
  let k = 0;
  const U = new I();
  for (let o = 0; o < g; o++) {
    const c = n.getX(o), v = n.getY(o), P = n.getZ(o), y = d ? d.getY(o) : 0, W = `${c},${v},${P}`;
    l.has(W) || (l.set(W, k), U.set(c, v, P), U.applyMatrix4(t.matrixWorld), _.push(U.x, U.y, U.z, y), k++), f[o] = l.get(W);
  }
  const E = [];
  new I(), new I();
  const R = /* @__PURE__ */ new Set(), D = (o, c) => {
    A.has(o) ? A.get(o).push(c) : A.set(o, [c]);
  }, Z = (o, c) => {
    const v = o + "-" + c, P = c + "-" + o;
    if (R.has(v) || R.has(P))
      return;
    const y = E.length / 4;
    E.push(o, c, 0, 0), D(o, y), D(c, y), R.add(v);
  }, V = u.index.array;
  for (let o = 0; o < V.length; o += 3) {
    const c = f[V[o]], v = f[V[o + 1]], P = f[V[o + 2]];
    Z(c, v), Z(P, v), Z(c, P);
    const y = C.length;
    C.push([c, v, P]), q[V[o]] = y, q[V[o + 1]] = y, q[V[o + 2]] = y;
  }
  const B = [], h = new Uint32Array(k);
  for (let o = 0; o < k; o++) {
    h[o] = B.length;
    const c = A.get(o) || [];
    if (c.length == 0)
      debugger;
    B.push(c.length, ...c);
  }
  return {
    vFaces: new Uint32Array(C.flat()),
    //vec3[]
    vVertexToFace: new Uint32Array(q),
    // uint
    springsPointer: new Uint32Array(h),
    springsPerVertexArray: new Uint32Array(B),
    uniqueCount: k,
    // unique vertices
    indices: f,
    // for each vertice, stores the index of the unique one in the vPos array
    vPos: new Float32Array(_),
    // 4 components, a vector 3 positions of the unique vertices ( in world space ) + the weight
    springs: new Uint32Array(E)
    // Pair of index points in vPos representing a spring 
  };
}
function Kt(t, a, u = 1) {
  const n = [];
  let d;
  return t.traverseAncestors((g) => {
    g instanceof Et && (d = g);
  }), t.traverse((g) => {
    (g.userData.stickto || g.userData.clothCollider) && n.push({
      position: g,
      radius: 0
    });
  }), n.forEach((g) => {
    var f;
    const l = g.position;
    let A;
    if (l.userData.stickto && (A = (f = a.getBoneByName) == null ? void 0 : f.call(a, l.userData.stickto.replaceAll(/[\.\:]/g, "")), !A))
      throw new Error("Bone not found for collider: " + l.userData.stickto) + " ???";
    d.attach(l), g.radius = Math.abs(l.getWorldScale(X).x) * u, A == null || A.attach(l);
  }), n;
}
function Qt(t, a, u) {
  if ("isNodeMaterial" in t) {
    const n = t;
    return n.positionNode = a, n.normalNode = u, n;
  } else {
    const n = new Ht({
      side: Ct,
      // wireframe:true,  
      wireframe: t.wireframe,
      flatShading: t.flatShading,
      transparent: t.transparent,
      depthWrite: t.depthWrite,
      depthTest: t.depthTest
    });
    return n.positionNode = a, n.normalNode = u, n.color = t.color, n.map = t.map, n.emissive = t.emissive, n.emissiveMap = t.emissiveMap, n.emissiveIntensity = t.emissiveIntensity, n.roughness = t.roughness, n.roughnessMap = t.roughnessMap, n.metalness = t.metalness, n.metalnessMap = t.metalnessMap, n.normalMap = t.normalMap, n.normalScale = t.normalScale, n.alphaMap = t.alphaMap, n.opacity = t.opacity, n.transparent = t.transparent, n.aoMap = t.aoMap, n;
  }
}
function te(t, a, u) {
  t.updateWorldMatrix(!0, !1);
  const n = {
    colorAttributeName: "color",
    logStats: !1,
    stiffness: 0.2,
    dampening: 0.96,
    colliderRadiusMultiplier: 1,
    windPerSecond: new I(0, 0, 0),
    gravityPerSecond: new I(0, -9.8, 0),
    updateMaterial: Qt,
    magnets: 0,
    maskMultiplier: 1,
    teleportDistance: 2,
    ...u
  }, d = u != null && u.collidersRoot ? Kt(u.collidersRoot, t.skeleton, n.colliderRadiusMultiplier) : [], {
    indices: g,
    uniqueCount: l,
    vPos: A,
    springs: f,
    springsPointer: _,
    springsPerVertexArray: q,
    vFaces: C,
    vVertexToFace: k
  } = Jt(t, n.colorAttributeName);
  if (n.logStats) {
    console.group("Stats"), console.log("vertices", l), console.log("edges", f.length / 4), console.log("faces", C.length / 3);
    for (let e = 0; e < l; e++) {
      let s = !1;
      for (let r = 0; r < f.length; r += 4)
        if (f[r] === e || f[r + 1] === e) {
          s = !0;
          break;
        }
      s || console.log("WARNING!: vertex", e, "has no strings! wtf?");
    }
    console.groupEnd();
  }
  t.geometry.setAttribute("uniqueIndex", new pt(g, 1)), t.geometry.setAttribute("faceIndex", new pt(k, 1));
  const U = T(n.stiffness), E = T(n.dampening), R = T(n.maskMultiplier), D = T(0), Z = T(n.teleportDistance), V = T(n.gravityPerSecond, "vec3"), B = T(n.windPerSecond, "vec3"), h = z(A, "vec4"), o = z(l, "vec3"), c = new Uint32Array(l * 2);
  for (let e = 0; e < l; e++)
    c[e * 2] = _[e], c[e * 2 + 1] = 0;
  const v = z(c, "uvec2"), P = z(
    q,
    "uint"
  ), y = f.length / 4, W = g.length, K = z(f, "uvec4"), nt = z(y * 3, "vec3"), vt = z(C, "uvec3"), st = z(g, "uint"), L = z(Math.max(1, n.magnets), "vec4"), b = T(0, "uint"), ot = Rt(t), rt = Bt(t), yt = new Float32Array(Math.max(1, (d == null ? void 0 : d.length) ?? 0) * 4), Q = new _t(yt, 4), it = Lt(Q, "vec4"), H = T(new qt()), Mt = N(() => {
    w(p.greaterThanEqual(W), () => O());
    const e = st.element(p), s = h.element(e), r = o.element(e), i = ot.mul(rt);
    s.xyz.assign(i), r.assign(bt(0, 0, 0));
  })().compute(W).setName("Initialize skinning points"), St = N(() => {
    w(p.greaterThanEqual(W), () => O());
    const e = st.element(p), s = h.element(e), r = s.w.mul(R).toVar(), i = ot.mul(rt), x = s.xyz.sub(i).length().greaterThan(Z);
    s.xyz.assign(Yt(s.xyz, i, et(x, 1, r)));
  })().compute(W).setName("Update skinning points"), wt = N(() => {
    w(p.greaterThanEqual(gt(y)), () => O());
    const e = K.element(p), s = ft(e.z, "float"), r = h.element(e.x), m = h.element(e.y).sub(r).toVar(), x = m.length().max(1e-6).toVar(), S = x.sub(s).mul(U).mul(m).mul(0.5).div(x);
    nt.element(p).assign(S);
  })().compute(y).setName("computeSpringForces"), At = N(() => {
    w(p.greaterThanEqual(l), () => O());
    const e = h.element(p), s = e.xyz, r = e.w.oneMinus().mul(R);
    w(r.equal(0), () => O());
    const i = o.element(p);
    i.mulAssign(E);
    const { x: m, y: x } = v.element(p), S = P.element(m), M = m.add(1).toVar("ptrStart"), G = M.add(S).toVar("ptrEnd");
    ht({ start: M, end: G, type: "uint", condition: "<" }, ({ i: F }) => {
      const Y = P.element(F).toVar("springId"), $ = K.element(Y).toVar(), j = nt.element(Y), J = et($.x.equal(p), 1, -1);
      i.addAssign(j.mul(J));
    }), i.addAssign(V.mul(D).mul(D));
    const It = $t(s, 1, jt).sub(0.2).mul(0.1).mul(B);
    if (i.addAssign(It.mul(D)), d)
      for (let F = 0; F < d.length; F++) {
        const Y = it.element(F).xyz, $ = it.element(F).w, j = s.add(i).sub(Y), J = j.length(), Wt = $.sub(J).max(0).mul(j).div(J);
        i.addAssign(Wt.mul(0.5));
      }
    i.mulAssign(r);
    const Ut = i.length(), mt = 0.01;
    w(Ut.greaterThan(mt), () => {
      i.assign(i.normalize().mul(mt));
    }), o.element(p).assign(i), w(x.greaterThan(0), () => {
      const F = L.element(x.sub(1)), Y = F.xyz, $ = F.w;
      w($.greaterThan(0), () => {
        const j = Y.sub(s).mul($);
        s.addAssign(j);
      });
    }).Else(() => {
      s.addAssign(i);
    });
  })().compute(l), Pt = N(() => {
    w(p.lessThan(y), () => {
      const e = K.element(p), s = e.z, r = e.x, i = e.y, m = h.element(r).xyz, M = h.element(i).xyz.sub(m).length().max(1e-6);
      s.assign(ft(M, "uint"));
    });
  })().compute(y).setName("calculate Rest Lengths"), Vt = N(() => {
    const e = L.element(b).xyz, s = gt(0).toVar(), r = Xt(1e4).toVar("minDist");
    ht(l, ({ i }) => {
      const S = h.element(i).xyz.sub(e).length(), M = v.element(i).y;
      w(M.equal(0).and(S.lessThan(r)), () => {
        r.assign(S), s.assign(i);
      });
    }), w(r.lessThan(1e4), () => {
      v.element(s).y.assign(b.add(1));
    });
  })().compute(1).setName("assign Vertices To Magnet"), Ft = N(() => {
    w(p.lessThan(l), () => {
      const e = v.element(p);
      w(e.y.equal(b.toUint().add(1)), () => {
        e.y.assign(0);
      });
    });
  })().compute(l).setName("remove Vertices From Magnet"), Tt = N(() => {
    const e = xt("uniqueIndex", "uint"), s = h.element(e).xyz;
    return H.mul(s);
  })();
  t.isSkinnedMesh = !1;
  const at = N(() => {
    const e = xt("faceIndex", "uint"), s = vt.element(e), r = h.element(s.x).toVar(), i = h.element(s.y).toVar(), m = h.element(s.z).toVar(), x = i.sub(r), S = m.sub(r), M = Zt(x, S).normalize(), G = H.transformDirection(M);
    return Gt(G);
  })().toVarying(), zt = et(Ot, at, at.negate()), Nt = () => {
    if (!(d != null && d.length))
      return;
    const e = Q.array;
    for (let s = 0; s < d.length; s++) {
      const r = d[s];
      r.position instanceof I ? X.copy(r.position) : (r.position.updateMatrixWorld(!0), r.position.getWorldPosition(X)), e[s * 4] = X.x, e[s * 4 + 1] = X.y, e[s * 4 + 2] = X.z, e[s * 4 + 3] = r.radius;
    }
    Q.needsUpdate = !0;
  };
  t.material = n.updateMaterial(t.material, Tt, zt), H.value.copy(t.matrixWorld).invert();
  let ct = !1;
  const lt = () => a.compute(Mt);
  requestAnimationFrame(() => {
    lt(), a.compute(Pt), ct = !0;
  });
  let tt = 0;
  return {
    stiffnessUniform: U,
    dampeningUniform: E,
    gravityUniform: V,
    windUniform: B,
    colliders: d,
    mesh: t,
    reset: lt,
    /** 
     * Runs the cloth simulation...
     * 
     * @param delta seconds passed since last render
     * @param steps number of steps to run the simulation ( more steps = more "stable" but slower ) 
     */
    update: (e, s = 360) => {
      if (!ct) return;
      t.updateMatrixWorld(), H.value.copy(t.matrixWorld).invert(), Nt();
      const r = Math.min(e, 1 / 60), m = 1 / s;
      for (D.value = m, tt += r, a.compute(St); tt >= m; )
        tt -= m, a.compute(wt), a.compute(At);
    },
    /**
     * Grab the closest vertex to the given magnet. An object to update the magnet position is returned. 
     * This is designed so that when you call this, it is assumed to be during a "grab" action. You then
     * should call the `deactivate` callback to produce the "release" action.
     * 	
     * @param magnetIndex Index of the magnet to use.
     * @param worldPos World position. This object now controls the position of the magnet. you can change the XYZ.
     * @param strength Strength of the magnet. Default is .5.
     * @returns An object with update and release methods.
     */
    activateMagnet: (e, s, r = 1) => {
      const i = new I(), m = () => (s instanceof I ? i.copy(s) : s.getWorldPosition(i), i), x = (M, G, ut) => {
        L.value.setXYZW(e, M, G, ut, r), L.value.needsUpdate = !0;
      };
      t.updateMatrixWorld(!0), b.value = e, b.needsUpdate = !0;
      const S = m();
      return x(S.x, S.y, S.z), a.compute(Vt), {
        update: () => {
          const M = m();
          x(M.x, M.y, M.z);
        },
        updatePosition: x,
        deactivate: () => {
          L.value.setXYZW(e, 0, 0, 0, 0), L.value.needsUpdate = !0, b.value = e, a.compute(Ft);
        }
      };
    }
  };
}
class ee {
}
/**
 * Turns the vertex painted parts of a skinned mesh into a cloth simulation.
 * Red paint is assumed to be the part of the mesh that should be simulated.
 * The rest is assumed to be white. 
 * 
	 * @param mesh The skinned mesh to turn into a cloth simulation.
 * @param renderer The renderer ( because we need to run compute shaders )
 * @param options The options for the simulation.
 * @returns The cloth simulation's API.
 */
dt(ee, "onSkinnedMesh", te);
export {
  ee as SimpleCloth
};
//# sourceMappingURL=index.js.map
