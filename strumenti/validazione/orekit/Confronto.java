import com.google.gson.*;
import java.io.*;
import java.nio.*;
import java.nio.file.*;
import java.util.*;
import org.hipparchus.geometry.euclidean.threed.Vector3D;
import org.hipparchus.ode.nonstiff.DormandPrince853Integrator;
import org.orekit.bodies.*;
import org.orekit.data.*;
import org.orekit.forces.drag.*;
import org.orekit.forces.gravity.*;
import org.orekit.forces.gravity.potential.*;
import org.orekit.forces.radiation.*;
import org.orekit.frames.*;
import org.orekit.models.earth.atmosphere.*;
import org.orekit.orbits.*;
import org.orekit.propagation.*;
import org.orekit.propagation.numerical.NumericalPropagator;
import org.orekit.time.*;
import org.orekit.utils.*;

/**
 * Il propagatore numerico di Keplario contro Orekit (CS GROUP), la libreria di meccanica orbitale usata da agenzie e operatori.
 *
 * Gli stessi casi di ../propagatore/casi.json, con tutti i modelli presi da Orekit: gravità (algoritmo di Holmes e Featherstone), rotazione della Terra IERS 2010,
 * Sole, Luna e pianeti da JPL DE440, relatività, maree solide, radiazione con ombra e penombra, NRLMSISE-00. Dal sito vengono solo i dati che devono essere uguali:
 * i coefficienti EGM2008 (data/gravita_terra.json), UT1 − UTC e polo (data/eop.json).
 * Due differenze volute, che prova_motore.js toglie anche alla pagina prima di confrontare:
 *   - il termine di de Sitter manca: DeSitterRelativity della versione 14.0 prende la velocità della Terra negli assi dell'equatore solare e la moltiplica
 *     per quella del satellite in EME2000 (1,7 cm in tre giorni a 42 000 km; il confronto con GMAT controlla questo termine);
 *   - la marea polare è attorno al polo medio delle convenzioni del 2010, la pagina usa il polo secolare che l'IERS ha adottato nel 2018.
 * Assi EME2000, quelli della pagina. Scrive ../propagatore/orekit.json: prova_motore.js confronta il motore della pagina con quei numeri, senza bisogno di Java.
 *
 * Uso (Java 21 e Maven; pom.xml qui accanto):
 *   mvn -q dependency:copy-dependencies -DoutputDirectory=lib
 *   curl -o dati/lnxp1550p2650.440 https://ssd.jpl.nasa.gov/ftp/eph/planets/Linux/de440/linux_p1550p2650.440        (102 MB)
 *   java -cp 'lib/*' Confronto.java [cartella del sito] [cartella dei dati]
 */
public class Confronto {
    static final Gson GSON = new Gson();
    static JsonObject leggi(Path p) throws IOException { return GSON.fromJson(Files.readString(p), JsonObject.class); }
    static double[] serie(JsonObject j, String k, double scala) { JsonArray a = j.getAsJsonArray(k); double[] v = new double[a.size()]; long s = 0; for (int i = 0; i < v.length; i++) { s += a.get(i).getAsLong(); v[i] = s * scala; } return v; }

    /** coefficienti del sito in un file ICGEM che Orekit sa leggere */
    static void gravita(Path sito, Path dati) throws IOException {
        JsonObject j = leggi(sito.resolve("data/gravita_terra.json")); int n = j.get("grado").getAsInt();
        DoubleBuffer v = ByteBuffer.wrap(Base64.getDecoder().decode(j.get("dati").getAsString())).order(ByteOrder.LITTLE_ENDIAN).asDoubleBuffer();
        StringBuilder s = new StringBuilder("product_type gravity_field\nmodelname EGM2008_sito\nearth_gravity_constant " + j.get("gm_km3s2").getAsDouble() * 1e9 + "\nradius " + j.get("raggio_km").getAsDouble() * 1e3
            + "\nmax_degree " + n + "\nerrors no\nnorm fully_normalized\ntide_system tide_free\n\nkey L M C S\nend_of_head ======\n");
        for (int l = 0, i = 0; l <= n; l++) for (int m = 0; m <= l; m++, i++) s.append("gfc ").append(l).append(' ').append(m).append(' ').append(l == 0 ? 1.0 : v.get(2 * i)).append(' ').append(v.get(2 * i + 1)).append('\n');
        Files.writeString(dati.resolve("egm2008_sito.gfc"), s);
    }

    public static void main(String[] arg) throws Exception {
        Locale.setDefault(Locale.ROOT);
        Path sito = Path.of(arg.length > 0 ? arg[0] : "../../..").toAbsolutePath().normalize(), dati = Path.of(arg.length > 1 ? arg[1] : "dati");
        gravita(sito, dati);
        DataContext.getDefault().getDataProvidersManager().addProvider(new DirectoryCrawler(dati.toFile()));
        int[][] sal = {{1972, 1, 10}, {1972, 7, 11}, {1973, 1, 12}, {1974, 1, 13}, {1975, 1, 14}, {1976, 1, 15}, {1977, 1, 16}, {1978, 1, 17}, {1979, 1, 18}, {1980, 1, 19}, {1981, 7, 20}, {1982, 7, 21}, {1983, 7, 22}, {1985, 7, 23}, {1988, 1, 24},
            {1990, 1, 25}, {1991, 1, 26}, {1992, 7, 27}, {1993, 7, 28}, {1994, 7, 29}, {1996, 1, 30}, {1997, 7, 31}, {1999, 1, 32}, {2006, 1, 33}, {2009, 1, 34}, {2012, 7, 35}, {2015, 7, 36}, {2017, 1, 37}};
        TimeScalesFactory.clearUTCTAIOffsetsLoaders();
        TimeScalesFactory.addUTCTAIOffsetsLoader(() -> { List<OffsetModel> l = new ArrayList<>(); for (int[] q : sal) l.add(new OffsetModel(new DateComponents(q[0], q[1], 1), q[2])); return l; });
        TimeScale utc = TimeScalesFactory.getUTC();
        // UT1 − UTC e polo del sito, un valore al giorno
        JsonObject e = leggi(sito.resolve("data/eop.json")); double[] u = serie(e, "u", e.get("su").getAsDouble()), x = serie(e, "x", e.get("sp").getAsDouble()), y = serie(e, "y", e.get("sp").getAsDouble());
        int mjd0 = e.get("mjd0").getAsInt(); double as = Constants.ARC_SECONDS_TO_RADIANS;
        FramesFactory.clearEOPHistoryLoaders();
        FramesFactory.addEOPHistoryLoader(IERSConventions.IERS_2010, (conv, st) -> {
            for (int i = 1; i < u.length - 1; i++) { int mjd = mjd0 + i; if (mjd < 61300) continue; AbsoluteDate t = new AbsoluteDate(new DateComponents(DateComponents.MODIFIED_JULIAN_EPOCH, mjd), utc); EOPOrigin o = new EOPOrigin(new DateComponents(2026, 12, 23), "data/eop.json");
                st.add(new EOPEntry(mjd, u[i], -(u[i + 1] - u[i - 1]) / 2, x[i] * as, y[i] * as, Double.NaN, Double.NaN, 0, 0, 0, 0, ITRFVersion.ITRF_2020, t, EopDataType.FINAL, o, o, o)); } });
        Frame eme = FramesFactory.getEME2000(), itrf = FramesFactory.getITRF(IERSConventions.IERS_2010, true);
        CelestialBody sole = CelestialBodyFactory.getSun(), luna = CelestialBodyFactory.getMoon();
        OneAxisEllipsoid wgs = new OneAxisEllipsoid(6378137.0, 1 / 298.257223563, itrf), sfera = new OneAxisEllipsoid(6378137.0, 0, itrf);
        JsonObject fuori = new JsonObject(); fuori.addProperty("fonte", "Orekit 14.0, JPL DE440, EGM2008 e parametri IERS del sito"); JsonObject casi = new JsonObject(); fuori.add("casi", casi);
        for (JsonElement q : GSON.fromJson(Files.readString(sito.resolve("strumenti/validazione/propagatore/casi.json")), JsonArray.class)) {
            JsonObject c = q.getAsJsonObject(); String nome = c.get("nome").getAsString(); int n = c.get("N").getAsInt(); double durata = c.get("durata_s").getAsDouble(), passo = c.get("passo_uscita_s").getAsDouble();
            AbsoluteDate t0 = new AbsoluteDate(c.get("epoca").getAsString().replace("Z", ""), utc); double[] s = new double[6]; for (int i = 0; i < 6; i++) s[i] = c.getAsJsonArray("y0").get(i).getAsDouble() * 1000;
            NormalizedSphericalHarmonicsProvider campo = GravityFieldFactory.getConstantNormalizedProvider(n, n, t0); double mu = campo.getMu(), massa = 1000;
            boolean maree = c.has("maree") && c.get("maree").getAsBoolean();
            double r0 = Math.hypot(Math.hypot(s[0], s[1]), s[2]), v0 = Math.hypot(Math.hypot(s[3], s[4]), s[5]), hmax = 0.5 * 2 * Math.PI * r0 / v0 / Math.min(n, 18.4 / Math.log(r0 / campo.getAe()));
            DormandPrince853Integrator in = new DormandPrince853Integrator(1e-6, hmax, new double[] {1e-7, 1e-7, 1e-7, 1e-10, 1e-10, 1e-10, 1e-3}, new double[] {1e-14, 1e-14, 1e-14, 1e-14, 1e-14, 1e-14, 1e-9});
            NumericalPropagator p = new NumericalPropagator(in); p.setOrbitParamsType(OrbitParamsType.CARTESIAN); p.setMu(mu);
            p.setInitialState(new SpacecraftState(new CartesianOrbit(new PVCoordinates(new Vector3D(s[0], s[1], s[2]), new Vector3D(s[3], s[4], s[5])), eme, t0, mu)).withMass(massa));
            p.addForceModel(new HolmesFeatherstoneAttractionModel(itrf, campo));
            for (JsonElement b : c.getAsJsonArray("terzi")) p.addForceModel(new ThirdBodyAttraction(CelestialBodyFactory.getBody(Character.toUpperCase(b.getAsString().charAt(0)) + b.getAsString().substring(1))));
            if (c.has("rel") && c.get("rel").getAsBoolean()) { p.addForceModel(new Relativity(mu)); p.addForceModel(new LenseThirringRelativity(mu, itrf)); }
            if (maree) p.addForceModel(new SolidTides(itrf, campo.getAe(), mu, campo.getTideSystem(), IERSConventions.IERS_2010, TimeScalesFactory.getUT1(IERSConventions.IERS_2010, true), sole, luna));
            if (c.has("srp") && c.get("srp").isJsonObject()) { SolarRadiationPressure f = new SolarRadiationPressure(149597870700.0, 4.54e-6, sole, sfera, new IsotropicRadiationSingleCoefficient(c.getAsJsonObject("srp").get("CrAm").getAsDouble() * massa, 1.0));
                f.addOccultingBody(luna, 1737400.0); p.addForceModel(f); }
            if (c.has("drag") && c.get("drag").isJsonObject()) { JsonObject d = c.getAsJsonObject("drag"); double f107 = d.get("f107").getAsDouble(), f107a = d.get("f107a").getAsDouble(), ap = d.get("ap").getAsDouble();
                NRLMSISE00InputParameters sw = new NRLMSISE00InputParameters() { public AbsoluteDate getMinDate() { return AbsoluteDate.PAST_INFINITY; } public AbsoluteDate getMaxDate() { return AbsoluteDate.FUTURE_INFINITY; }
                    public double getDailyFlux(AbsoluteDate t) { return f107; } public double getAverageFlux(AbsoluteDate t) { return f107a; } public double[] getAp(AbsoluteDate t) { double[] a = new double[7]; Arrays.fill(a, ap); return a; } };
                p.addForceModel(new DragForce(new NRLMSISE00(sw, sole, wgs).withLocalSolarTimeMode(NRLMSISE00.LocalSolarTimeMode.MEAN), new IsotropicDragBuilder(d.get("CdAm").getAsDouble() * massa).addDragCoeff(1.0).build())); }
            List<double[]> out = new ArrayList<>();
            p.getMultiplexer().add(passo, st -> { PVCoordinates w = st.getPVCoordinates(eme); Vector3D r = w.getPosition(), v = w.getVelocity(); out.add(new double[] {st.getDate().durationFrom(t0), r.getX() / 1e3, r.getY() / 1e3, r.getZ() / 1e3, v.getX() / 1e3, v.getY() / 1e3, v.getZ() / 1e3}); });
            long ms = System.currentTimeMillis(); p.propagate(t0.shiftedBy(durata)); double[] f = out.get(out.size() - 1);
            JsonObject o = new JsonObject(); JsonArray t = new JsonArray(), yy = new JsonArray(); for (double[] z : out) { t.add(Math.round(z[0] * 1e6) / 1e6); JsonArray a = new JsonArray(); for (int i = 1; i < 7; i++) { double k = i < 4 ? 1e8 : 1e11; a.add(Math.round(z[i] * k) / k); } yy.add(a); } o.add("t", t); o.add("y", yy);
            casi.add(nome, o);
            System.out.printf("%-26s %4d uscite, %5.1f s, stato finale %.4f %.4f %.4f%n", nome, out.size(), (System.currentTimeMillis() - ms) / 1e3, f[1], f[2], f[3]);
        }
        Files.writeString(sito.resolve("strumenti/validazione/propagatore/orekit.json"), GSON.toJson(fuori));
    }
}
