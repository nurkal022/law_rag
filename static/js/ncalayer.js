class NCALayerClient {
  sign(dataBase64) {
    return new Promise((resolve, reject) => {
      let ws;
      try { ws = new WebSocket('wss://127.0.0.1:13579/'); }
      catch (e) { return reject(new Error('Не удалось подключиться к NCALayer. Установите и запустите NCALayer: https://pki.gov.kz/ncalayer')); }
      const timer = setTimeout(() => {
        try { ws.close(); } catch(e){}
        reject(new Error('NCALayer не ответил в течение 60 секунд'));
      }, 60000);
      let sent = false;
      const sendSign = () => {
        sent = true;
        ws.send(JSON.stringify({
          module: 'kz.gov.pki.knca.commonUtils',
          method: 'createCAdESFromBase64',
          args: ['PKCS12', 'SIGNATURE', dataBase64, false],
        }));
      };
      ws.onopen = sendSign;
      ws.onmessage = (e) => {
        let r;
        try { r = JSON.parse(e.data); }
        catch (err) { return; }
        console.log('NCALayer msg:', r);
        // First message is a handshake: {result: {version: "..."}} — just ignore it
        if (r && r.result && r.result.version && !('code' in r)) {
          if (!sent) sendSign();
          return;
        }
        clearTimeout(timer);
        ws.close();
        const payload = r.responseObject || r.result;
        const code = r.code;
        const isOk = code === 'OK' || code === 200 || (payload && !r.message && !r.errorCode);
        if (isOk && payload) {
          const sig = typeof payload === 'string' ? payload : (payload.result || payload.data || payload);
          resolve(sig);
        } else {
          const msg = r.message || r.errorCode || JSON.stringify(r);
          reject(new Error('NCALayer: ' + msg));
        }
      };
      ws.onerror = () => {
        clearTimeout(timer);
        reject(new Error('Не удалось подключиться к NCALayer. Убедитесь что он запущен.'));
      };
    });
  }
}
window.NCALayerClient = NCALayerClient;
