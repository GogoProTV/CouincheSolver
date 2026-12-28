/* Les calculs lourds, compilés d'avance : le serveur est prêt tout de suite. Traduction exacte de calcul.py
   et de _placer (mains.py). Pour recompiler :
   gcc -O3 -shared -fPIC -nostdlib -fno-stack-protector -fno-builtin -o calcul.so calcul.c */
typedef long long I;
typedef unsigned long long U;
#define DEBUT (8 + 32 * 16)
static I SUP[6][32], BAT[6][32], PTS[6][32], FOR[6][32], SOM[6][4][256];

void preparer(const I *sup, const I *bat, const I *pts, const I *force, const I *somme) {
  for (int a = 0; a < 6; a++) {
    for (int c = 0; c < 32; c++) { SUP[a][c] = *sup++; BAT[a][c] = *bat++; PTS[a][c] = *pts++; FOR[a][c] = *force++; }
    for (int s = 0; s < 4; s++) for (int o = 0; o < 256; o++) SOM[a][s][o] = *somme++;
  }
}

static I res(I j, I n, I dem, I mc, I jm, I tot, I faits, I cap, I a, I b, I at, I sel, I *M) {
  I cas = -1, hint = -1, lo = 0, hi = 0, cle = 0;
  if (n == 0) {
    if (faits == 8) return 0;
    I r = M[0] | M[1] | M[2] | M[3];
    hi = 10 + (cap & 1 ? 90 : 0);
    for (int s = 0; s < 4; s++) hi += SOM[at][s][r >> 8 * s & 255];
    if (hi <= a) return hi;
    if (b <= 0) return 0;
    if (faits < 7) {
      cle = r | j << 32 | cap << 34 | sel << 36;
      cas = DEBUT + 2 * (I)((U)cle * 0x9E3779B97F4A7C15ULL >> 47);
      if (M[cas] == cle) {
        I x = M[cas + 1];
        lo = x & 511; hi = x >> 9 & 511; hint = x >> 18;
        if (lo >= b || lo == hi) return lo;
        if (hi <= a) return hi;
        if (lo > a) a = lo;
        if (hi < b) b = hi;
      }
    }
  }
  I a0 = a, b0 = b, m = M[j], leg = m;
  if (n) {
    I f = m & (255LL << 8 * dem);
    if (f) {
      leg = f;
      if (at == 4 || at == dem) { I h = f & SUP[at][mc]; if (h) leg = h; }
    } else if (at < 4 && ((jm - j) & 3) != 2) {
      I t = m & (255LL << 8 * at);
      if (t) {
        if (mc >> 3 == at) { I h = t & SUP[at][mc]; if (h) leg = h; }
        else leg = t;
      }
    }
  }
  I autres = M[(j + 1) & 3] | M[(j + 2) & 3] | M[(j + 3) & 3];
  int ami = n > 0 && ((jm - j) & 3) == 2;
  I *C = M + 8 + 16 * (4 * faits + n), *Q = C + 8, N = 0;
  for (I x = leg; x; x &= x - 1) {
    I c = __builtin_ctzll(x);
    int dbl = 0;
    for (I i = 0; i < N; i++) {
      I d = C[i];
      if (d >> 3 == c >> 3 && PTS[at][d] == PTS[at][c]) {
        I e = (SUP[at][c] ^ SUP[at][d]) & ~(1LL << c | 1LL << d);
        if (!(e & autres) && !(n && (e >> mc & 1))) { dbl = 1; break; }
      }
    }
    if (dbl) continue;
    I q = PTS[at][c];
    if (n == 0) q = !(SUP[at][c] & autres) ? 60 + q + (c >> 3 == at ? 8 : 0) : -q;
    else if (BAT[at][mc] >> c & 1) {
      int sur = 1;
      for (I y = n + 1; y < 4; y++) { I k = (j + y - n) & 3; if (((k - j) & 1) && (M[k] & BAT[at][c])) sur = 0; }
      q = sur ? 50 + q : 10 - q - FOR[at][c];
      if (ami) q -= 20;
    } else q = ami ? 20 + q : -q - (c >> 3 == at ? 5 : 0);
    if (c == hint) q = 1000;
    I i = N++;
    for (; i > 0 && Q[i - 1] < q; i--) { Q[i] = Q[i - 1]; C[i] = C[i - 1]; }
    Q[i] = q; C[i] = c;
  }
  int ns = !(j & 1);
  I best = ns ? -9999 : 9999, coup = -1;
  for (I i = 0; i < N; i++) {
    I c = C[i], nm = mc, nj = jm, v, t = tot + PTS[at][c];
    M[j] ^= 1LL << c;
    if (n == 0 || (BAT[at][mc] >> c & 1)) { nm = c; nj = j; }
    if (n < 3) v = res((j + 1) & 3, n + 1, n ? dem : c >> 3, nm, nj, t, faits, cap, a, b, at, sel, M);
    else {
      I nc = cap & (nj & 1 ? 2 : 1);
      if (faits == 7) t += nc ? 100 : 10;
      I g = nj & 1 ? 0 : t;
      v = g + res(nj, 0, 0, 0, 0, 0, faits + 1, nc, a - g, b - g, at, sel, M);
    }
    M[j] ^= 1LL << c;
    if (ns) { if (v > best) { best = v; coup = c; } if (v > a) a = v; }
    else { if (v < best) { best = v; coup = c; } if (v < b) b = v; }
    if (a >= b) break;
  }
  if (cas >= 0) {
    if (M[cas] != cle) { lo = 0; hi = 400; }
    if (best <= a0) { if (best < hi) hi = best; }
    else if (best >= b0) { if (best > lo) lo = best; }
    else lo = hi = best;
    M[cas] = cle; M[cas + 1] = lo | hi << 9 | coup * (1LL << 18);
  }
  return best;
}

static I apres(I j, I n, I dem, I mc, I jm, I tot, I faits, I cap, I c, I a, I b, I at, I sel, I *M) {
  I nm = mc, nj = jm, t = tot + PTS[at][c];
  if (n == 0 || (BAT[at][mc] >> c & 1)) { nm = c; nj = j; }
  if (n < 3) return res((j + 1) & 3, n + 1, n ? dem : c >> 3, nm, nj, t, faits, cap, a, b, at, sel, M);
  I nc = cap & (nj & 1 ? 2 : 1);
  if (faits == 7) t += nc ? 100 : 10;
  I g = nj & 1 ? 0 : t;
  return g + res(nj, 0, 0, 0, 0, 0, faits + 1, nc, a - g, b - g, at, sel, M);
}

void cartes(const I *H, I j, I n, I dem, I mc, I jm, I tot, I faits, I cap, I at, const I *cand, I nb, I sel, I *M, I *r) {
  for (int i = 0; i < 4; i++) M[i] = H[i];
  I autres = M[(j + 1) & 3] | M[(j + 2) & 3] | M[(j + 3) & 3], g = -1;
  for (I i = 0; i < nb; i++) {
    I c = cand[i], pareille = -1;
    for (I k = 0; k < i; k++) {
      I d = cand[k];
      if (d >> 3 == c >> 3 && PTS[at][d] == PTS[at][c]) {
        I e = (SUP[at][c] ^ SUP[at][d]) & ~(1LL << c | 1LL << d);
        if (!(e & autres) && !(n && (e >> mc & 1))) { pareille = k; break; }
      }
    }
    if (pareille >= 0) { r[i] = r[pareille]; continue; }
    M[j] ^= 1LL << c;
    I lo = 0, hi = 400;
    if (g < 0) g = tot + 60;
    while (lo < hi) {
      I b = g == lo ? g + 1 : g, v = apres(j, n, dem, mc, jm, tot, faits, cap, c, b - 1, b, at, sel, M);
      if (v < b) hi = v; else lo = v;
      g = v;
    }
    r[i] = g = lo;
    M[j] ^= 1LL << c;
  }
}

int placer(const double *P, const unsigned char *reste, const I *places, const double *u, I K, I *qui) {
  double Z[25][9][9];
  int cartes[32];
  for (I k = 0; k < K; k++, P += 96, reste += 32, places += 3, u += 32, qui += 32) {
    int N = 0;
    for (int c = 0; c < 32; c++) { qui[c] = -1; if (reste[c]) cartes[N++] = c; }
    int A = places[0], B = places[1];
    for (int a = 0; a <= A; a++) for (int b = 0; b <= B; b++) Z[N][a][b] = 0;
    Z[N][0][0] = 1;
    for (int i = N - 1; i >= 0; i--) {
      int c = cartes[i];
      for (int a = 0; a <= A; a++) for (int b = 0; b <= B; b++) {
        double z = 0;
        int d = N - i - a - b;
        if (d >= 0) {
          if (a) z += P[c] * Z[i + 1][a - 1][b];
          if (b) z += P[32 + c] * Z[i + 1][a][b - 1];
          if (d) z += P[64 + c] * Z[i + 1][a][b];
        }
        Z[i][a][b] = z;
      }
    }
    if (Z[0][A][B] <= 0) return 0;
    int a = A, b = B;
    for (int i = 0; i < N; i++) {
      int c = cartes[i];
      double x = u[c] * Z[i][a][b], q0 = a ? P[c] * Z[i + 1][a - 1][b] : 0, q1 = b ? P[32 + c] * Z[i + 1][a][b - 1] : 0;
      if (a && (x < q0 || (q1 <= 0 && N - i - a - b <= 0))) { qui[c] = 0; a--; }
      else if (b && (x < q0 + q1 || N - i - a - b <= 0)) { qui[c] = 1; b--; }
      else qui[c] = 2;
    }
  }
  return 1;
}
