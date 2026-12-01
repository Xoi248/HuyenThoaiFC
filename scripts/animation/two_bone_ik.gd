class_name TwoBoneIK
extends RefCounted
## Module 07 - basic analytic two-bone IK (authoring only; results are baked into rotation tracks, runtime never runs IK).
## Chains: arm_near/arm_far (upper_arm -> forearm -> hand start = wrist), leg_near/leg_far (thigh -> shin -> foot start = ankle).
## target: character-space position for the chain end joint (wrist / ankle).
## Bone lengths are never changed: an unreachable target straightens / folds the chain toward it (reachable = false).
## bend "natural" = the lower-joint solution inside its PRODUCTION range (the anatomical flexion side; the rest pose is already
## slightly flexed, so "natural" is defined by the joint's own limits, not by the sign of the delta), "reverse" = the other one.
## The solution between the two analytic candidates is chosen deterministically (preferred bend, then closest to the
## current lower delta), so it never flips while the target passes the straight-arm singularity.
## clamp_limits: deltas outside the PRODUCTION (soft) range are clamped and REPORTED in "clamped".


static func solve(rig: AnimRig, chain: String, target: Vector2, rot_deg: Dictionary, pos_px: Dictionary = {}, bend: String = "natural",
		clamp_limits: bool = true) -> Dictionary:
	if not AnimRig.IK_CHAINS.has(chain):
		return {"ok": false, "error": "unknown IK chain '%s'" % chain}
	var names: Array = AnimRig.IK_CHAINS[chain]
	var up := String(names[0])
	var lo := String(names[1])
	var en := String(names[2])
	var g := rig.globals(rot_deg, pos_px)
	var par: Transform2D = g[rig.parent[up]]
	var tp := par.affine_inverse() * target
	var o: Vector2 = rig.rest_pos[up]
	if pos_px.has(up):
		o += pos_px[up] as Vector2
	var E: Vector2 = rig.rest_pos[lo]
	var F: Vector2 = rig.rest_pos[en]
	var le := E.length()
	var lf := F.length()
	var dvec := tp - o
	var dist := dvec.length()
	var dmin := absf(le - lf) + 1e-6
	var dmax := le + lf - 1e-6
	var reachable := dist >= dmin and dist <= dmax
	var dc := clampf(dist, dmin, dmax)
	var cval := clampf((dc * dc - le * le - lf * lf) / (2.0 * le * lf), -1.0, 1.0)
	var ang_e := E.angle()
	var ang_f := F.angle()
	var sgn := float(rig.motion_sign.get(lo, 1))
	var cur := float(rot_deg.get(lo, 0.0))
	var best := 0.0
	var best_key := [99, 1e18, 1e18]
	for s: float in [1.0, -1.0]:
		var phi := s * acos(cval) + ang_e - ang_f
		var dl := rad_to_deg(wrapf(phi - float(rig.rest_rot[lo]), -PI, PI))
		var lim_lo := rig.soft_range(lo)
		var natural := (dl >= float(lim_lo[0]) - 1e-6 and dl <= float(lim_lo[1]) + 1e-6) if lim_lo.size() == 2 else dl * sgn >= -1e-6
		var want := natural if bend == "natural" else not natural
		var key := [0 if want else 1, absf(dl - cur), dl]
		if key[0] < best_key[0] or (key[0] == best_key[0] and (key[1] < best_key[1] or (key[1] == best_key[1] and key[2] < best_key[2]))):
			best_key = key
			best = dl
	var dl_final := best
	var phi_f := deg_to_rad(dl_final) + float(rig.rest_rot[lo])
	var Wv := E + F.rotated(phi_f)
	var du := rad_to_deg(wrapf(dvec.angle() - Wv.angle() - float(rig.rest_rot[up]), -PI, PI))
	var clamped := {}
	if clamp_limits:
		for b: String in [up, lo]:
			var v := du if b == up else dl_final
			var lim := rig.soft_range(b)
			if lim.size() == 2 and (v < float(lim[0]) - 1e-9 or v > float(lim[1]) + 1e-9):
				var nv := clampf(v, float(lim[0]), float(lim[1]))
				clamped[b] = {"requested_deg": v, "clamped_deg": nv}
				if b == up:
					du = nv
				else:
					dl_final = nv
	var res := rot_deg.duplicate()
	res[up] = du
	res[lo] = dl_final
	var eff: Vector2 = rig.joint_positions(res, pos_px)[en]["start"]
	return {"ok": true, "chain": chain, "rotation": {up: du, lo: dl_final}, "reachable": reachable, "error_px": eff.distance_to(target),
		"clamped": clamped, "bend": bend, "lengths_px": [le, lf], "effector": eff, "target": target}


## FK/IK blend (authoring helper): w = 0 -> FK deltas, w = 1 -> IK deltas (per bone, linear in delta degrees)
static func blend(fk: Dictionary, ik: Dictionary, w: float) -> Dictionary:
	var out := fk.duplicate()
	for b: Variant in ik.keys():
		out[b] = lerpf(float(fk.get(b, 0.0)), float(ik[b]), clampf(w, 0.0, 1.0))
	return out
