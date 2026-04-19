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
      ws.onopen = () => {
        ws.send(JSON.stringify({
          module: 'kz.gov.pki.knca.commonUtils',
          method: 'createCAdESFromBase64',
          args: ['PKCS12', 'SIGNATURE', dataBase64, false],
        }));
      };
      ws.onmessage = (e) => {
        clearTimeout(timer);
        let r;
        try { r = JSON.parse(e.data); }
        catch (err) { ws.close(); return reject(new Error('Некорректный ответ NCALayer')); }
        console.log('NCALayer response:', r);
        ws.close();
        const payload = r.responseObject || r.result;
        if ((r.code === 'OK' || r.code === 200) && payload) {
          resolve(typeof payload === 'string' ? payload : (payload.result || payload.data || payload));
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
