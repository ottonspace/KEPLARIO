import XCTest

/// Installa Keplario sulla schermata Home di un iPhone simulato e lo tocca come farebbe una persona.
/// Controlla che l'app riempia lo schermo e che ogni tocco arrivi al comando giusto; il server (server.py) scrive il registro.
final class ProvaIPhone: XCTestCase {
  let casa = XCUIApplication(bundleIdentifier: "com.apple.springboard")
  let safari = XCUIApplication(bundleIdentifier: "com.apple.mobilesafari")
  let cartella = ProcessInfo.processInfo.environment["CARTELLA"] ?? "/tmp/iphone"
  var base = "", nome = "", numero = 0, tocchi = 0, annullati = 0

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
  func trascina(_ x: CGFloat, _ y: CGFloat, _ dy: CGFloat, _ che: String) {
    dico("TRASCINO «\(che)» da \(Int(x)),\(Int(y)) di \(Int(dy))"); punto(x, y).press(forDuration: 0.05, thenDragTo: punto(x, y + dy)); aspetta(1.5)
  }

  /// Centro di un comando sullo schermo, secondo la pagina.
  func dove(_ testo: String, prove: Int = 12) -> CGPoint? {
    for _ in 0..<prove { let p = chiedi("_dove?x=" + codifica(testo)).split(separator: ",").compactMap { Double($0) }
      if p.count == 4 { return CGPoint(x: p[0], y: p[1]) }; aspetta(0.7) }
    dico("NON TROVATO «\(testo)»"); return nil
  }

  /// Tocca un comando come un dito e controlla che sia stato lui a riceverlo. Un tocco che iOS annulla si conta e si ripete una volta.
  func premiWeb(_ testo: String) {
    for _ in 1...2 {
      aspetta(0.9); guard let p = dove(testo) else { XCTFail("\(nome): «\(testo)» non trovato"); return }
      _ = chiedi("_ultimo"); dico("TOCCO su «\(testo)» in \(Int(p.x)),\(Int(p.y))"); punto(p.x, p.y).tap(); tocchi += 1
      var su = ""
      for _ in 0..<15 where su.isEmpty { su = chiedi("_ultimo"); if su.isEmpty { aspetta(0.4) } }
      if su.hasPrefix("click") { XCTAssertTrue(su.contains(String(testo.prefix(20))), "\(nome): toccato «\(testo)», ricevuto da \(su)"); return }
      annullati += 1; dico("ANNULLATO «\(testo)»: \(su.isEmpty ? "nessuna risposta" : su)")
    }
    XCTFail("\(nome): «\(testo)» non risponde ai tocchi")
  }

  /// L'app comincia sotto l'ora e finisce sopra la linea in fondo, a 20 punti dal bordo: nessuna fascia vuota. La versione «Prima» si misura soltanto.
  func misure(_ quando: String) {
    let m = chiedi("_misure").split(separator: ",").compactMap { Double($0) }
    guard m.count == 5 else { XCTFail("\(nome): nessuna misura"); return }
    let vuoto = m[0] - min(m[4], 20) - m[2], cima = m[1] - m[3]
    dico("MISURE \(quando): schermo \(Int(m[0])), app da \(Int(m[1])) a \(Int(m[2])), vuoto in fondo \(Int(vuoto)), scarto in cima \(Int(cima))")
    if nome != "Prima" { XCTAssertLessThan(abs(vuoto), 1.5, "\(nome), \(quando): vuoto in fondo"); XCTAssertLessThan(abs(cima), 1.5, "\(nome), \(quando): scarto in cima") }
  }

  /// Colore dello schermo in un punto, da 0 a 255 per canale.
  func colore(_ foto: CGImage, _ x: CGFloat, _ y: CGFloat) -> [Int] {
    let k = CGFloat(foto.width) / casa.frame.width, w = CGFloat(foto.width), h = CGFloat(foto.height)
    guard let c = CGContext(data: nil, width: 1, height: 1, bitsPerComponent: 8, bytesPerRow: 4, space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return [] }
    c.draw(foto, in: CGRect(x: -(x * k).rounded(), y: -(h - 1 - (y * k).rounded()), width: w, height: h))
    guard let p = c.data?.assumingMemoryBound(to: UInt8.self) else { return [] }
    return (0..<3).map { Int(p[$0]) }
  }

  /// Con lo stile «black» la zona dell'ora la dipinge iOS: del colore della barra se in cima alla pagina trova un elemento fermo. Se non lo trova resta
  /// nera e, da iOS 27, la cima della pagina è sfocata.
  func cima(_ quando: String) {
    guard nome == "Nuova", let f = XCUIScreen.main.screenshot().image.cgImage else { return }
    let ora = colore(f, 16, 8), barra = colore(f, 3, 68); dico("CIMA \(quando): dietro l'ora \(ora), barra \(barra)")
    XCTAssertTrue(zip(ora, barra).allSatisfy { abs($0 - $1) < 3 } && ora.reduce(0, +) > 15, "\(quando): iOS non riconosce la barra in cima, su iOS 27 sarebbe sfocata")
  }

  /// Cerca un elemento di iOS per nome o identificativo; lo tocca se c'è.
  @discardableResult
  func premi(_ app: XCUIApplication, _ nomi: [String], entro: Double = 8) -> Bool {
    let e = app.descendants(matching: .any).matching(NSPredicate(format: "label IN %@ OR identifier IN %@", nomi, nomi)).firstMatch
    guard e.waitForExistence(timeout: entro) else { print("@@ non trovato: \(nomi)"); return false }
    print("@@ premo \(nomi[0]) in \(e.frame)")
    e.tap(); aspetta(1.2); return true
  }

  // MARK: installazione da Safari, come fa una persona

  func installa() -> Bool {
    for volta in 1...3 {
      safari.terminate(); safari.launch(); aspetta(2)
      safari.open(URL(string: base + "_installa")!); aspetta(4)
      var c = false
      for _ in 0..<3 where !c {      // la prima volta Safari mostra un suggerimento al posto del menu
        if !premi(safari, ["MoreMenuButton", "More"], entro: 5) { premi(safari, ["ShareButton"], entro: 2) }
        c = premi(safari, ["ShareButton", "Share", "Share…"], entro: 4)
      }
      aspetta(1.5)
      var fatto = premi(safari, ["Add to Home Screen"], entro: 2)
      if !fatto { premi(safari, ["View More", "More"], entro: 2); fatto = premi(safari, ["Add to Home Screen"], entro: 4) }
      if !fatto { safari.swipeUp(); fatto = premi(safari, ["Add to Home Screen"], entro: 4) }
      aspetta(1.5); premi(safari, ["Add"], entro: 6); aspetta(2)
      XCUIDevice.shared.press(.home)
      if casa.icons[nome].waitForExistence(timeout: 6) { return true }
      foto("non-installata-\(volta)")
    }
    XCTFail("\(nome): icona non aggiunta alla schermata Home"); return false
  }

  func apri() {
    let icona = casa.icons[nome]; aspetta(1)
    for _ in 0..<3 where !icona.isHittable { casa.swipeLeft(); aspetta(1) }
    dico("APRO dalla schermata Home"); icona.tap(); aspetta(10)
    _ = dove("Explore the 3D Sky", prove: 90)      // la prima apertura, sull'iPhone appena acceso, può durare un minuto
  }

  // MARK: il giro

  func giro() {
    guard installa() else { return }
    apri(); premiWeb("Explore the 3D Sky"); aspetta(4); foto("cielo"); misure("Cielo"); cima("Cielo")
    for _ in 1...5 { premiWeb("Keplario"); premiWeb("Explore the 3D Sky") }                    // avanti e indietro dall'ingresso
    premiWeb("Keplario"); aspetta(2); foto("ingresso"); misure("ingresso"); cima("ingresso"); premiWeb("Explore the 3D Sky")
    for t in ["Engineering", "Vehicle", "Trajectory", "Overview", "Orbit", "Sheet", "Follow", "View Earth", "Link"] { premiWeb(t) }
    foto("dopo-i-tasti")
    if let p = dove("Engineering") {
      trascina(p.x, p.y, 7, "Engineering, dito che scivola appena"); foto("dito-che-scivola")
      trascina(p.x, p.y + 60, -60, "contenuto della scheda"); foto("scheda-trascinata")
    }
    trascina(200, 90, 60, "barra in alto"); misure("dopo i trascinamenti")
    premiWeb("Search satellite, probe or planet"); aspetta(2); foto("tastiera")
    punto(200, 250).tap(); aspetta(2); foto("tastiera-chiusa"); misure("dopo la tastiera")
    premiWeb("Lab"); aspetta(1); foto("menu-lab")
    premiWeb("Orbits and manoeuvres"); aspetta(8); foto("laboratorio"); cima("Laboratorio")
    premiWeb("Attitude and control"); aspetta(6); foto("laboratorio-assetto"); cima("Laboratorio, seconda pagina")
    premiWeb("Sky"); aspetta(6); foto("di-nuovo-cielo"); misure("Cielo dal Laboratorio"); cima("Cielo dal Laboratorio")
    dico("TOCCHI \(tocchi), annullati da iOS \(annullati)")
  }

  /// La versione scelta per il confronto (di solito quella in linea).
  func test1Prima() throws { try XCTSkipIf(ProcessInfo.processInfo.environment["PRIMA"] ?? "" == "", "nessun confronto chiesto"); base = "http://localhost:8901/"; nome = "Prima"; giro() }
  /// Questa versione aperta da un'icona messa quando la barra di stato era trasparente.
  func test2Icona() { base = "http://localhost:8902/"; nome = "Icona"; giro() }
  /// Questa versione installata adesso.
  func test3Nuova() { base = "http://localhost:8903/"; nome = "Nuova"; giro() }
}
