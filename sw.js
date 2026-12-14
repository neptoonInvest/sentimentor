/* =====================================================
   NEPTOON WEALTH · SENTIMENTOR
   SERVICE WORKER · VERSION 1.0

   NETWORK ONLY
   No caching of financial data or application code.
===================================================== */

const SW_VERSION = "sentimentor-v1.0";


/* =====================================================
   INSTALL
===================================================== */

self.addEventListener("install",event=>{

  event.waitUntil(

    self.skipWaiting()

  );

});


/* =====================================================
   ACTIVATE
===================================================== */

self.addEventListener("activate",event=>{

  event.waitUntil(

    self.clients.claim()

  );

});


/* =====================================================
   NETWORK ONLY
===================================================== */

self.addEventListener("fetch",event=>{

  // Let the browser handle all network requests normally.
  // No service worker caching or response interception.

});
