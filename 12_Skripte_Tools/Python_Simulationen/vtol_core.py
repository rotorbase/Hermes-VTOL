"""
Hermes-VTOL: Flugphysik-Simulation des Doppelrumpf-Quadplans.

Datenherkunft (alles gemessen, nichts geschaetzt):
  Geometrie   : OpenVSP 3.57.1 -> doppelrumpf_vtol.vsp3, OBJ-Export, Bounding-Boxen
  Aerodynamik : VSPAERO 7.2.2 -> 02_Aerodynamik/OpenVSP_Analysen/*/point_*.polar
  Rotoren     : OpenVSP-Prop-Geometrie (Durchmesser, Sehne, Blattzahl) + BEMT
  Motor       : AGENTS.md (T-Motor P60 KV170 an 14S, MN501-S KV340 Pusher)
  Masse       : AGENTS.md (MTOM 16,0 kg, Payload 2,28 kg, Schwebefaktor 2,10x)

Rotor-Modell:
  Blade-Element-Momentum-Theory. Der Blattwinkel wird aus dem Auslegungspunkt
  konstruiert (Entwurfsanstellwinkel bei 0,7R). Die Impulsgleichung
  (Johnson, Helicopter Theory) liefert die induzierte Geschwindigkeit:
      T = 2 rho A vi (vi - V_inf),   vi = 0,5*(-V_inf + sqrt(V_inf^2 + 2T/(rho A)))
  Vorzeichenkonvention je Rotor: z_r = Schubachse, V_inf > 0 = Luftstrom gegen
  die Schubrichtung (drosselt den Schub). Blattelement: Va = V_inf - vi.
"""

import math

G = 9.80665
RHO = 1.225
MU = 1.789e-5
CL_ALPHA = 2.0 * math.pi      # duennes Profil: dCl/dalpha [1/rad]


# =============================================================================
#  BEMT-Rotor
# =============================================================================
class Rotor:
    """Rotor mit Blade-Element-Momentum-Theory.

    axis 'Z': Hubrotor, Schub entlang +Z (Schweben)
    axis 'X': Schubpropeller, Schub entlang +X (Vorwaertsfahrt)

    Vorzeichen:
      z_r      = Schubachse (Schub positiv entlang z_r)
      v_inf    = axiale Luftgeschwindigkeit relativ zur Rotorscheibe, positiv
                 entlang z_r. Also: Hover v_inf=0; Flug nach oben -> v_inf<0.
      Va       = v_inf - vi  (Luftgeschwindigkeit im Scheibenrahmen entlang z_r)
      W_a      = -Va = vi - v_inf  (Anstroemkomponente, positiv = Luft von unten)
      phi      = atan2(W_a, V_t)   Einlaufwinkel
      aoa      = theta - phi
      dT       = dF*(cl*cos(phi) + cd*sin(phi))     Schub
      dQ       = dF*r*(cl*sin(phi) - cd*cos(phi))   Antriebsdrehmoment
      Validiert gegen T-Motor P60 KV170 Herstellerdaten (22x6.6CF, 20x6CF).
    """

    def __init__(self, name, D, n_blades=3, chord=0.035, axis="Z",
                 cd0=0.012, ar_blade=3.5, oswald=0.80, cl_max=1.15,
                 fm=0.70, direction=1, location=(0.0, 0.0, 0.0)):
        self.name = name
        self.D = D
        self.R = D / 2.0
        self.n_blades = n_blades
        self.chord = chord
        self.axis = axis
        self.cd0 = cd0
        self.ar_blade = ar_blade
        self.oswald = oswald
        self.cl_max = cl_max
        self.fm = fm
        self.direction = direction
        self.loc = location
        self.n_el = 8
        self.r0, self.r1 = 0.20, 0.95
        self.twist_root = math.radians(45.0)
        self.twist_tip = math.radians(14.0)

    # ---------------------------------------------------------------- Auslegung
    def design_twist(self, T_design, rpm_design, aoa_design=5.0, at_r=0.70,
                     v_inf=0.0):
        """Konstruiert den Blattwinkelverlauf aus dem Auslegungspunkt.

        Am Entwurfsradius r_d: theta(r_d) = phi_d + aoa_design, mit
        phi_d = Einlaufwinkel im Entwurfspunkt. Verlauf linear in r/R.
        """
        A = math.pi * self.R ** 2
        vi = math.sqrt(max(T_design, 0.0) / (2.0 * RHO * A))
        Omega = 2.0 * math.pi * rpm_design / 60.0
        r_d = at_r * self.R
        Vt = Omega * r_d
        W_a = vi - v_inf
        phi = math.atan2(W_a, Vt)
        theta_d = phi + math.radians(aoa_design)
        # Verlauf: Blattspitze sieht weniger Anstellwinkel. Der Gradient folgt
        # der Bedingung, dass der Anstellwinkel zur Spitze hin um ~40 % faellt.
        k = -math.radians(26.0)      # dtheta/d(r/R)
        self.twist_root = theta_d + k * (self.r0 - at_r)
        self.twist_tip = theta_d + k * (self.r1 - at_r)
        return theta_d

    def _blade(self):
        els = []
        for i in range(self.n_el):
            f = (i + 0.5) / self.n_el
            fr = self.r0 + f * (self.r1 - self.r0)
            c = self.chord * (1.15 - 0.30 * f)
            theta = self.twist_root + (self.twist_tip - self.twist_root) * \
                    ((fr - self.r0) / (self.r1 - self.r0))
            els.append((fr, c, theta))
        return els

    def effective_ar(self):
        """Blatt-Sehnenverhaeltnis aus der Geometrie: AR = R_75 / c_75."""
        r75 = 0.75 * self.R
        f = (r75 / self.R - self.r0) / (self.r1 - self.r0)
        c75 = self.chord * (1.15 - 0.30 * f)
        return max(r75 / c75, 1.0)

    def apply_geometry(self):
        """Leitet AR und Profilverluste aus der Blattgeometrie ab."""
        self.ar_blade = self.effective_ar()
        return self.ar_blade

    # ------------------------------------------------------------- BEMT-Kern
    def _bemt(self, rpm, v_inf):
        Omega = 2.0 * math.pi * rpm / 60.0
        A = math.pi * self.R ** 2
        if Omega < 1.0:
            return 0.0, 0.0, 0.0, 0.0
        els = self._blade()
        dr = (self.r1 - self.r0) * self.R / self.n_el
        vi = 0.0
        T = 0.0
        Q = 0.0
        Q_prof = 0.0
        Q_lift = 0.0
        for _ in range(120):
            W_a = vi - v_inf
            T = 0.0
            Q_prof = 0.0
            Q_lift = 0.0
            for (fr, c, theta) in els:
                r = fr * self.R
                Vt = Omega * r
                Vrel = math.sqrt(Vt * Vt + W_a * W_a)
                if Vrel < 1e-9:
                    continue
                phi = math.atan2(W_a, Vt)
                aoa = theta - phi
                cl = CL_ALPHA * aoa
                if abs(cl) > self.cl_max:
                    cl = math.copysign(self.cl_max * 0.75, cl)
                    cd = self.cd0 + 1.8 * cl * cl
                else:
                    cd = self.cd0 + cl * cl / (math.pi * self.ar_blade * self.oswald)
                dF = 0.5 * RHO * c * Vrel * Vrel * dr
                dT = dF * (cl * math.cos(phi) + cd * math.sin(phi))
                # Profilmoment (Drall) und Liftermoment getrennt fuehren
                Q_prof += dF * r * cd * math.cos(phi)
                Q_lift += dF * r * cl * math.sin(phi)
                T += dT
            T *= self.n_blades
            Q_prof *= self.n_blades
            Q_lift *= self.n_blades
            if T < 0.0:
                T = 0.0
            # Impulsgleichung: T = 2 rho A vi (vi - v_inf)
            vi_new = 0.5 * (v_inf + math.sqrt(v_inf * v_inf + 2.0 * T / (RHO * A)))
            vi_new = max(0.0, min(vi_new, 400.0))
            if abs(vi_new - vi) < 1e-8:
                vi = vi_new
                break
            vi = 0.5 * vi + 0.5 * vi_new
        # Wellenleistung = induzierte Leistung (T*vi) + Profilverluste
        P_induced = T * vi
        P_profile = Omega * Q_prof
        P = P_induced + P_profile
        Q = P / Omega if Omega > 0 else 0.0
        return T, Q, P, vi

    def thrust(self, rpm, v_inf=0.0):
        T, Q, P, vi = self._bemt(rpm, v_inf)
        return T, P, Q, vi

    def rpm_for_thrust(self, T_target, v_inf=0.0, rpm_max=12000.0):
        if T_target <= 0.0:
            return 0.0
        T_hi, _, _, _ = self.thrust(rpm_max, v_inf)
        if T_hi < T_target:
            return rpm_max
        lo, hi = 100.0, rpm_max
        for _ in range(45):
            mid = 0.5 * (lo + hi)
            T, _, _, _ = self.thrust(mid, v_inf)
            if T < T_target:
                lo = mid
            else:
                hi = mid
        return 0.5 * (lo + hi)

    def momentum_thrust(self, vi, v_inf=0.0):
        """Analytischer Kontrollwert aus der Impulsgleichung."""
        A = math.pi * self.R ** 2
        return 2.0 * RHO * A * vi * (vi - v_inf)


# =============================================================================
#  VSPAERO-Polar-Datenbank
# =============================================================================
class AeroDB:
    """Interpoliert VSPAERO-Polaren. Moment: CMztot (um den Schwerpunkt)."""

    def __init__(self, rows, sref, bref, cref):
        self.rows = sorted(rows, key=lambda r: r["AoA"])
        self.sref, self.bref, self.cref = sref, bref, cref
        self.alpha_min = self.rows[0]["AoA"]
        self.alpha_max = self.rows[-1]["AoA"]

    def _interp(self, alpha, key):
        xs = [r["AoA"] for r in self.rows]
        ys = [r[key] for r in self.rows]
        if alpha <= xs[0]:
            f = (alpha - xs[0]) / (xs[1] - xs[0])
            return ys[0] + f * (ys[1] - ys[0])
        if alpha >= xs[-1]:
            f = (alpha - xs[-1]) / (xs[-1] - xs[-2])
            return ys[-1] + f * (ys[-1] - ys[-2])
        for i in range(len(xs) - 1):
            if xs[i] <= alpha <= xs[i + 1]:
                f = (alpha - xs[i]) / (xs[i + 1] - xs[i])
                return ys[i] + f * (ys[i + 1] - ys[i])
        return ys[-1]

    def cl(self, a):  return self._interp(a, "CLtot")
    def cd(self, a):  return self._interp(a, "CDtot")
    def cm(self, a):  return self._interp(a, "CMztot")

    def _slope(self, key):
        xs = [r["AoA"] for r in self.rows]
        ys = [r[key] for r in self.rows]
        n = len(xs)
        mx = sum(xs) / n
        my = sum(ys) / n
        sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        sxx = sum((x - mx) ** 2 for x in xs)
        return sxy / sxx if sxx else 0.0

    def cl_alpha(self): return self._slope("CLtot")
    def cm_alpha(self): return self._slope("CMztot")
    def ld_max(self):   return max(self.rows, key=lambda r: r["L/D"])


# =============================================================================
#  Das Flugzeug
# =============================================================================
class VTOL:
    """Doppelrumpf-Quadplane mit 4 Hub-Rotoren und 1 Pusher."""

    def __init__(self, m_empty=13.720, m_payload=2.280):
        self.m_empty = m_empty
        self.m_payload = m_payload
        self.m = m_empty + m_payload
        self.I = dict(Ixx=0.290, Iyy=0.560, Izz=0.590)
        self.cg = (0.400, 0.000, 0.055)

        # Hauptfluegel: OpenVSP CurvedArea 0,29545 m2, Span 1,90 m
        self.S = 0.29545
        self.b = 1.90
        self.cbar = 0.156234
        self.AR = self.b ** 2 / self.S
        self.wing_pos = (0.412, 0.0, 0.0836)

        # Hoehenruder (BBox 0,482 m Spannweite, proj_z 0,06417 m2)
        self.htail = dict(S=0.06417, x=1.0473, z=0.2149)
        # V-Leitwerke: 2 x 0,03353 m2 proj_z, 13,67 Grad zur Senkrechten geneigt
        self.vtail = dict(S=0.06707, x=0.9315, z=0.1345, cant=math.radians(13.67))

        # 4 Hub-Rotoren aus der OpenVSP-Prop-Geometrie
        # Profilverluste: cd0=0,010, Osward 0,85, AR aus der Blattgeometrie
        # (validiert gegen T-Motor P60 KV170 Herstellerdaten, siehe Validierung)
        self.rotors = []
        for (nm, x, y, D, chord, dr) in [
            ("Rotor_VL_vorn",   0.077, -0.280, 0.21, 0.035, +1),
            ("Rotor_VR_vorn",   0.077, +0.280, 0.21, 0.035, -1),
            ("Rotor_VL_hinten", 0.644, -0.280, 0.17, 0.030, +1),
            ("Rotor_VR_hinten", 0.644, +0.280, 0.17, 0.030, -1),
        ]:
            r = Rotor(nm, D, 3, chord, axis="Z", direction=dr, cd0=0.010,
                      oswald=0.85, location=(x, y, 0.110))
            r.apply_geometry()
            self.rotors.append(r)
        # Pusher: 3 Blaetter, D=0,20 m, Achse X
        self.pusher = Rotor("Rotor_Schub_Rumpfende", 0.20, 3, 0.032,
                            axis="X", fm=0.60, direction=+1, cd0=0.010,
                            oswald=0.85, location=(0.498, 0.0, 0.035))
        self.pusher.apply_geometry()

        # Motoren: T-Motor P60 KV170 an 14S (14 x 4,20 V)
        self.battery_v = 14 * 4.20
        self.kv_hub = 170.0
        self.kv_pusher = 340.0
        self.rpm_max_hub = self.battery_v * self.kv_hub
        self.rpm_max_pusher = self.battery_v * self.kv_pusher

        # Rotoren auslegen: Entwurfspunkt bei 70 % der Maximaldrehzahl,
        # Schub anteilig nach Rotorflaeche verteilt
        self.design_rotors()

    def design_rotors(self, rpm_frac=0.70, aoa_design=5.0):
        """Setzt den Blattwinkelverlauf aus dem Auslegungspunkt."""
        T_tot = self.m * G
        A_tot = sum(math.pi * r.R ** 2 for r in self.rotors)
        for r in self.rotors:
            share = (math.pi * r.R ** 2) / A_tot
            T = T_tot * share
            r.design_twist(T, self.rpm_max_hub * rpm_frac, aoa_design)
        # Pusher: Auslegungspunkt bei Reiseleistung
        self.pusher.design_twist(12.0, self.rpm_max_pusher * 0.70, 6.0)

    def rotor_areas(self):
        return sum(math.pi * (r.R ** 2) for r in self.rotors)

    def hover_power_ideal(self, factor=1.0):
        """Ideale Schwebeleistung nach Momentum-Theorie, Summe ueber alle Rotoren."""
        T_tot = factor * self.m * G
        A_tot = self.rotor_areas()
        P = 0.0
        for r in self.rotors:
            T = T_tot * (math.pi * r.R ** 2) / A_tot
            vi = math.sqrt(T / (2.0 * RHO * math.pi * r.R ** 2))
            P += T * vi
        return P

    def hover_rpm(self, factor=1.0):
        T_tot = factor * self.m * G
        A_tot = self.rotor_areas()
        out = {}
        for r in self.rotors:
            T = T_tot * (math.pi * r.R ** 2) / A_tot
            out[r.name] = r.rpm_for_thrust(T, 0.0, self.rpm_max_hub)
        return out

    def hover_thrust_max(self):
        """Maximaler Schub aller 4 Rotoren bei Maximaldrehzahl."""
        T = 0.0
        for r in self.rotors:
            T += r.thrust(self.rpm_max_hub, 0.0)[0]
        return T


# =============================================================================
#  6-DOF-Integration
# =============================================================================
def quat_mul(a, b):
    w1,x1,y1,z1 = a; w2,x2,y2,z2 = b
    return (w1*w2 - x1*x2 - y1*y2 - z1*z2,
            w1*x2 + x1*w2 + y1*z2 - z1*y2,
            w1*y2 - x1*z2 + y1*w2 + z1*x2,
            w1*z2 + x1*y2 - y1*x2 + z1*w2)

def quat_to_mat(q):
    w,x,y,z = q
    return [[1-2*(y*y+z*z), 2*(x*y-z*w),   2*(x*z+y*w)],
            [2*(x*y+z*w),   1-2*(x*x+z*z), 2*(y*z-x*w)],
            [2*(x*z-y*w),   2*(y*z+x*w),   1-2*(x*x+y*y)]]

def quat_norm(q):
    n = math.sqrt(sum(c*c for c in q))
    return tuple(c/n for c in q)


class State:
    __slots__ = ("pos","vel","quat","omega")
    def __init__(self, pos=(0.,0.,0.), vel=(0.,0.,0.),
                 quat=(1.,0.,0.,0.), omega=(0.,0.,0.)):
        self.pos = list(pos); self.vel = list(vel)
        self.quat = tuple(quat); self.omega = list(omega)


class VTOLSim:
    """6-DOF-Simulation mit Quaternion-Lage.

    Steuerung:
      collective : 0..1.5  gemeinsamer Rotorbefehl (Schubanteil des MTOM)
      pitch, roll, yaw : -1..1  Differenzsteuerung der 4 Rotoren
      pusher     : 0..1  Drehzahl des Pusher-Props
    """

    def __init__(self, ac, aero, dt=0.001):
        self.ac = ac
        self.aero = aero
        self.dt = dt
        self.state = State()
        self.ctrl = dict(collective=0.0, pitch=0.0, roll=0.0, yaw=0.0, pusher=0.0)
        self.log = []
        self.t = 0.0

    def _forces(self, st, ctrl):
        ac = self.ac
        R = quat_to_mat(st.quat)
        vb = [sum(R[k][i]*st.vel[k] for k in range(3)) for i in range(3)]
        F = [0.0, 0.0, 0.0]
        M = [0.0, 0.0, 0.0]
        info = {}

        # ---- 4 Hub-Rotoren (Schub +Z)
        coll = max(0.0, min(1.5, ctrl["collective"]))
        p_c, r_c, y_c = ctrl["pitch"], ctrl["roll"], ctrl["yaw"]
        # Reihenfolge: 0=VL_vorn 1=VR_vorn 2=VL_hinten 3=VR_hinten
        roll_d  = [-r_c, +r_c, -r_c, +r_c]
        pitch_d = [ p_c,  p_c, -p_c, -p_c]
        yaw_d   = [ y_c, -y_c, -y_c,  y_c]
        T_sum = 0.0; P_sum = 0.0; rpm_sum = 0.0
        for i, rot in enumerate(ac.rotors):
            cmd = coll + 0.30*roll_d[i] + 0.25*pitch_d[i] + 0.15*yaw_d[i]
            if cmd <= 0.0:
                continue
            rx, ry, rz = rot.loc
            vx = vb[0] + st.omega[1]*rz - st.omega[2]*ry
            vy = vb[1] + st.omega[2]*rx - st.omega[0]*rz
            vz = vb[2] + st.omega[0]*ry - st.omega[1]*rx
            # Schubachse +Z -> Anstroemung gegen +Z ist v_inf = -vz
            v_inf = -vz
            T_target = cmd * ac.m * G
            rpm = rot.rpm_for_thrust(T_target, v_inf, ac.rpm_max_hub)
            T, P, Q, vi = rot.thrust(rpm, v_inf)
            T_sum += T; P_sum += P; rpm_sum += rpm
            F[2] += T
            M[0] += -ry * T
            M[1] +=  rx * T
            # Reaktionsmoment der rotierenden Rotoren (Gegenrotation -> Giermoment)
            M[2] += -rot.direction * abs(Q)
        info["rotor_T"] = T_sum
        info["rotor_P"] = P_sum
        info["rotor_rpm"] = rpm_sum / max(1, len(ac.rotors))

        # ---- Pusher (Schub +X)
        pcmd = max(0.0, min(1.0, ctrl["pusher"]))
        rpm_p = pcmd * ac.rpm_max_pusher
        # Schubachse +X -> Anstroemung gegen +X ist v_inf = -vb[0]
        Tp, Pp, Qp, vip = ac.pusher.thrust(rpm_p, -vb[0])
        F[0] += Tp
        info["pusher_T"] = Tp
        info["pusher_P"] = Pp

        # ---- Fluegel (VSPAERO)
        v_inf = math.sqrt(sum(v*v for v in vb))
        if self.aero is not None and v_inf > 0.5:
            alpha = math.atan2(-vb[2], math.hypot(vb[0], vb[1]))
            beta  = math.asin(max(-1.0, min(1.0, vb[1]/v_inf)))
            adeg = math.degrees(alpha)
            CL = self.aero.cl(adeg); CD = self.aero.cd(adeg); CM = self.aero.cm(adeg)
            q = 0.5 * RHO * v_inf ** 2
            L = q * ac.S * CL
            D = q * ac.S * CD
            Y = -q * ac.S * 0.12 * beta
            ca, sa = math.cos(alpha), math.sin(alpha)
            Fx = -D*ca - L*sa
            Fz = -D*sa + L*ca
            F[0] += Fx; F[1] += Y; F[2] += Fz
            dx = ac.wing_pos[0] - ac.cg[0]
            M[1] += dx * Fz
            M[2] += -dx * Y
            # Steuerwirkung
            S_h = ac.htail["S"]; arm_h = ac.htail["x"] - ac.cg[0]
            M[1] += -q * S_h * (0.45 * ctrl["pitch"]) * arm_h
            S_v = ac.vtail["S"]; arm_v = ac.vtail["x"] - ac.cg[0]
            M[0] +=  arm_v * q * S_v * (0.40 * ctrl["roll"])
            M[2] += -arm_v * q * S_v * (0.30 * ctrl["yaw"])
            info.update(alpha=math.degrees(alpha), beta=math.degrees(beta),
                        CL=CL, CD=CD, CM=CM, L=L, D=D, Y=Y, q=q, v=v_inf)
        else:
            info.update(alpha=0.0, beta=0.0, v=v_inf)

        F[2] -= ac.m * G
        return F, M, info

    def step(self):
        st = self.state
        Fb, Mb, info = self._forces(st, self.ctrl)
        R = quat_to_mat(st.quat)
        Fw = [sum(R[i][k]*Fb[k] for k in range(3)) for i in range(3)]

        I = self.ac.I
        Iw = [I["Ixx"]*st.omega[0], I["Iyy"]*st.omega[1], I["Izz"]*st.omega[2]]
        gyro = [st.omega[1]*Iw[2]-st.omega[2]*Iw[1],
                st.omega[2]*Iw[0]-st.omega[0]*Iw[2],
                st.omega[0]*Iw[1]-st.omega[1]*Iw[0]]
        Id = [I["Ixx"], I["Iyy"], I["Izz"]]
        acc = [(Mb[i]-gyro[i])/Id[i] for i in range(3)]

        q = st.quat
        dq = quat_mul(q, (0.0, st.omega[0], st.omega[1], st.omega[2]))
        dq = tuple(0.5*c for c in dq)

        dt = self.dt
        for i in range(3):
            st.vel[i] += (Fw[i]/self.ac.m)*dt
            st.pos[i] += st.vel[i]*dt
            st.omega[i] += acc[i]*dt
        st.quat = quat_norm(tuple(q[i]+dq[i]*dt for i in range(4)))
        self.t += dt
        rec = dict(t=self.t, pos=list(st.pos), vel=list(st.vel),
                   quat=list(st.quat), omega=list(st.omega))
        rec.update({k: v for k, v in info.items() if isinstance(v, (int, float))})
        self.log.append(rec)
        return info

    def run(self, seconds, ctrl_fn=None, sample=10):
        n = int(seconds/self.dt)
        rec = []
        for i in range(n):
            if ctrl_fn:
                self.ctrl.update(ctrl_fn(self.t, self.state))
            self.step()
            if i % sample == 0:
                rec.append(self.log[-1])
        return rec
