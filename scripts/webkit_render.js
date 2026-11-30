// worklaude: render een HTML-bestand naar PNG met WebKit (de engine van Safari), zonder Chrome.
// Gebruik: osascript -l JavaScript webkit_render.js <html> <png> <breedte> <hoogte> <transparant 0|1>
ObjC.import('Cocoa');
ObjC.import('WebKit');

function spin(seconds) {
  $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(seconds));
}

function run(argv) {
  const htmlPath = argv[0], outPath = argv[1];
  const w = parseInt(argv[2], 10), h = parseInt(argv[3], 10), transparent = argv[4] === '1';
  $.NSApplication.sharedApplication.setActivationPolicy($.NSApplicationActivationPolicyProhibited);

  const rect = $.NSMakeRect(0, 0, w, h);
  const win = $.NSWindow.alloc.initWithContentRectStyleMaskBackingDefer(rect, $.NSWindowStyleMaskBorderless, $.NSBackingStoreBuffered, false);
  const conf = $.WKWebViewConfiguration.alloc.init;
  const wv = $.WKWebView.alloc.initWithFrameConfiguration(rect, conf);
  if (transparent) {
    wv.setValueForKey($.NSNumber.numberWithBool(false), 'drawsBackground');
    win.setOpaque(false);
    win.setBackgroundColor($.NSColor.clearColor);
  }
  win.setContentView(wv);
  win.setFrameOriginForce ? null : null;
  win.orderBack(null);

  const url = $.NSURL.fileURLWithPath(htmlPath);
  wv.loadFileURLAllowingReadAccessToURL(url, url.URLByDeletingLastPathComponent);
  let t = 0;
  while (wv.isLoading && t < 300) { spin(0.05); t++; }
  spin(1.5); // lettertypes laten laden

  let done = false, image = null;
  const cfg = $.WKSnapshotConfiguration.alloc.init;
  cfg.rect = rect;
  wv.takeSnapshotWithConfigurationCompletionHandler(cfg, function (img, err) { image = img; done = true; });
  t = 0;
  while (!done && t < 300) { spin(0.05); t++; }
  if (!image || image.isNil()) { return 'snapshot failed'; }

  const rep = $.NSBitmapImageRep.imageRepWithData(image.TIFFRepresentation);
  const png = rep.representationUsingTypeProperties($.NSBitmapImageFileTypePNG, $());
  png.writeToFileAtomically(outPath, true);
  return 'ok';
}
