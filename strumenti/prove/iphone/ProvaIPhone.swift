import XCTest

/// Installa Keplario sulla schermata Home di un iPhone simulato e lo tocca come farebbe una persona.
/// Il server (server.py) scrive nel registro che cosa ha ricevuto ogni tocco.
final class ProvaIPhone: XCTestCase {
  let casa = XCUIApplication(bundleIdentifier: "com.apple.springboard")
  let safari = XCUIApplication(bundleIdentifier: "com.apple.mobilesafari")
  let cartella = ProcessInfo.processInfo.environment["CARTELLA"] ?? "/tmp/iphone"
  var base = "", nome = "", numero = 0

  override func setUp() { continueAfterFailure = true }

  // MARK: strumenti

  func chiedi(_ percorso: String) -> String {
    guard let u = URL(string: base + percorso) else { return "" }
    return (try? String(contentsOf: u, encoding: .utf8)) ?? ""
  }
  func codifica(_ s: String) -> String { s.addingPercentEncoding(withAllowedCharacters: .alphanumerics) ?? "" }
  func dico(_ s: String) { print("@@ " + s); _ = chiedi("_nota?x=" + codifica(s)) }
  func foto(_ che: String) {
    numero += 1
    let f = String(format: "%@/%@-%02d-%@.png", cartella, nome, numero, che)
    do { try XCUIScreen.main.screenshot().pngRepresentation.write(to: URL(fileURLWithPath: f)); dico("foto \(numero) \(che)") }
    catch { print("@@ foto non scritta: \(error)") }
  }
  func aspetta(_ s: Double) { Thread.sleep(forTimeInterval: s) }
  func punto(_ x: CGFloat, _ y: CGFloat) -> XCUICoordinate { casa.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: x, dy: y)) }

  /// Tocca un punto dello schermo (in punti, dall'angolo in alto a sinistra), come un dito.
  func tocca(_ x: CGFloat, _ y: CGFloat, _ che: String) { dico("TOCCO su «\(che)» in \(Int(x)),\(Int(y))"); punto(x, y).tap(); aspetta(1.5) }
  func trascina(_ x: CGFloat, _ y: CGFloat, _ dy: CGFloat, _ che: String) {
    dico("TRASCINO «\(che)» da \(Int(x)),\(Int(y)) di \(Int(dy))"); punto(x, y).press(forDuration: 0.05, thenDragTo: punto(x, y + dy)); aspetta(1.5)
  }

  /// Centro di un comando secondo la pagina, più lo spostamento con cui la pagina è disegnata sullo schermo.
  func dove(_ testo: String) -> CGPoint? {
    for _ in 0..<8 { let p = chiedi("_dove?x=" + codifica(testo)).split(separator: ",").compactMap { Double($0) }
      if p.count == 4 { return CGPoint(x: p[0], y: p[1]) }; aspetta(1) }
    dico("NON TROVATO «\(testo)»"); return nil
  }
  func premiWeb(_ testo: String, giu: CGFloat = 0) { aspetta(0.8); if let p = dove(testo) { tocca(p.x, p.y + giu, testo) } }

  /// Cerca un elemento di iOS per nome o identificativo; lo tocca se c'è.
  @discardableResult
  func premi(_ app: XCUIApplication, _ nomi: [String], entro: Double = 8) -> Bool {
    let e = app.descendants(matching: .any).matching(NSPredicate(format: "label IN %@ OR identifier IN %@", nomi, nomi)).firstMatch
    guard e.waitForExistence(timeout: entro) else { print("@@ non trovato: \(nomi)"); return false }
    print("@@ premo \(nomi[0]) in \(e.frame)")
    e.tap(); aspetta(1.2); return true
  }

  // MARK: installazione da Safari, come fa una persona

  func installa() {
    safari.launch(); aspetta(2)
    safari.open(URL(string: base + "_installa")!); aspetta(4)
    var c = false
    for _ in 0..<3 where !c {      // la prima volta Safari mostra un suggerimento al posto del menu
      if !premi(safari, ["MoreMenuButton", "More"], entro: 5) { premi(safari, ["ShareButton"], entro: 2) }
      c = premi(safari, ["ShareButton", "Share", "Share…"], entro: 4)
    }
    aspetta(2)
    if nome == "Prima" { foto("condividi") }
    var fatto = premi(safari, ["Add to Home Screen"], entro: 4)
    if !fatto { premi(safari, ["View More", "More"], entro: 2); fatto = premi(safari, ["Add to Home Screen"], entro: 4) }
    if !fatto { safari.swipeUp(); fatto = premi(safari, ["Add to Home Screen"], entro: 4) }
    if !fatto { foto("senza-aggiungi"); print(safari.debugDescription.prefix(12000)) }
    aspetta(2)
    if !premi(safari, ["Add"], entro: 6) { foto("senza-add"); print(safari.debugDescription.prefix(12000)) }
    aspetta(3)
  }

  func apri() {
    XCUIDevice.shared.press(.home); aspetta(2)
    let icona = casa.icons[nome]
    for _ in 0..<3 where !(icona.exists && icona.isHittable) { casa.swipeLeft(); aspetta(1) }
    guard icona.exists else { foto("senza-icona"); XCTFail("icona \(nome) non trovata"); return }
    dico("APRO dalla schermata Home"); icona.tap(); aspetta(14)
  }

  // MARK: il giro

  func giro() {
    installa(); apri(); foto("ingresso")
    premiWeb("Explore the 3D Sky"); aspetta(5); foto("cielo")
    for t in ["Engineering", "Vehicle", "Trajectory", "Overview", "Orbit", "Data sheet", "Follow", "Earth view", "Link"] { premiWeb(t) }
    foto("dopo-i-tasti")
    if let p = dove("Engineering") {
      trascina(p.x, p.y, 7, "Engineering, dito che scivola appena"); foto("dito-che-scivola")
      trascina(p.x, p.y + 60, -60, "contenuto della scheda"); foto("scheda-trascinata")
    }
    trascina(200, 90, 60, "barra in alto"); foto("barra-trascinata")
    premiWeb("Vehicle")
    premiWeb("Lab"); aspetta(2); foto("menu-lab")
    premiWeb("Orbits and manoeuvres"); aspetta(8); foto("laboratorio")
    if let p = dove("Sky") { tocca(p.x, p.y, "Sky, secondo la pagina"); aspetta(6); foto("dopo-sky") }
  }

  func test1Prima() { base = "http://localhost:8901/"; nome = "Prima"; giro() }
  func test2Dopo() { base = "http://localhost:8902/"; nome = "Dopo"; giro() }
  func test3Nuova() { base = "http://localhost:8903/"; nome = "Nuova"; giro() }
}
