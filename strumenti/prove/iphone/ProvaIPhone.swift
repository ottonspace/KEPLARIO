import XCTest

/// Installa Keplario sulla schermata Home di un iPhone simulato e lo tocca come farebbe una persona.
/// Il server (server.py) scrive nel registro che cosa ha ricevuto ogni tocco.
final class ProvaIPhone: XCTestCase {
  let casa = XCUIApplication(bundleIdentifier: "com.apple.springboard")
  let safari = XCUIApplication(bundleIdentifier: "com.apple.mobilesafari")
  let web = XCUIApplication(bundleIdentifier: "com.apple.webapp")
  let base = ProcessInfo.processInfo.environment["INDIRIZZO"] ?? "http://localhost:8901/"
  let cartella = ProcessInfo.processInfo.environment["CARTELLA"] ?? "/tmp/iphone"
  var numero = 0

  // MARK: strumenti

  func chiedi(_ percorso: String) -> String {
    guard let u = URL(string: base + percorso) else { return "" }
    return (try? String(contentsOf: u, encoding: .utf8)) ?? ""
  }
  func codifica(_ s: String) -> String { s.addingPercentEncoding(withAllowedCharacters: .alphanumerics) ?? "" }
  func dico(_ s: String) { print("@@ " + s); _ = chiedi("_nota?x=" + codifica(s)) }
  func foto(_ nome: String) {
    numero += 1
    let f = String(format: "%@/%02d-%@.png", cartella, numero, nome)
    do { try XCUIScreen.main.screenshot().pngRepresentation.write(to: URL(fileURLWithPath: f)); dico("foto \(numero) \(nome)") }
    catch { print("@@ foto non scritta: \(error)") }
  }
  func aspetta(_ s: Double) { Thread.sleep(forTimeInterval: s) }

  /// Tocca un punto dello schermo (in punti, dall'angolo in alto a sinistra), come un dito.
  func tocca(_ x: CGFloat, _ y: CGFloat, _ che: String) {
    dico("TOCCO su «\(che)» in \(Int(x)),\(Int(y))")
    casa.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: x, dy: y)).tap()
    aspetta(1.2)
  }

  /// Cerca un elemento per nome o identificativo in un'app; lo tocca se c'è.
  @discardableResult
  func premi(_ app: XCUIApplication, _ nomi: [String], entro: Double = 8) -> Bool {
    let e = app.descendants(matching: .any).matching(NSPredicate(format: "label IN %@ OR identifier IN %@", nomi, nomi)).firstMatch
    guard e.waitForExistence(timeout: entro) else { print("@@ non trovato: \(nomi)"); return false }
    print("@@ premo \(nomi[0]) in \(e.frame)")
    e.tap(); aspetta(1.5); return true
  }

  // MARK: installazione da Safari

  func installa() {
    safari.launch(); aspetta(4)
    safari.open(URL(string: base)!); aspetta(15)
    foto("safari")
    print(safari.debugDescription.prefix(9000))
    if !premi(safari, ["ShareButton", "Share"], entro: 3) {
      if premi(safari, ["MoreMenuButton", "More", "PageFormatMenuButton"], entro: 5) {
        foto("menu"); print(safari.debugDescription.prefix(9000))
        premi(safari, ["ShareButton", "Share"], entro: 5)
      }
    }
    aspetta(3); foto("condividi")
    var fatto = premi(safari, ["Add to Home Screen"], entro: 4)
    if !fatto { premi(safari, ["View More", "More", "ViewMore"], entro: 2); fatto = premi(safari, ["Add to Home Screen"], entro: 4) }
    for _ in 0..<4 where !fatto { safari.swipeUp(); fatto = premi(safari, ["Add to Home Screen"], entro: 3) }
    if !fatto { print(safari.debugDescription.prefix(14000)) }
    aspetta(3); foto("aggiungi")
    if !premi(safari, ["Add"], entro: 6) { premi(casa, ["Add"], entro: 4); print(safari.debugDescription.prefix(14000)) }
    aspetta(4); foto("installata")
  }

  func apri() {
    let icona = casa.icons["Keplario"]
    if !icona.waitForExistence(timeout: 5) { XCUIDevice.shared.press(.home); aspetta(2) }
    for _ in 0..<3 where !icona.isHittable { casa.swipeLeft(); aspetta(1) }
    print("@@ icona \(icona.exists) \(icona.frame)")
    dico("APRO dalla schermata Home"); icona.tap()
  }

  func testGiro() throws {
    continueAfterFailure = true
    installa()
    apri(); aspetta(25); foto("ingresso")
    print(web.debugDescription.prefix(7000))
  }
}
