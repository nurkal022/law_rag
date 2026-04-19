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
          args: { storageName: 'PKCS12', keyType: 'SIGNATURE', data: dataBase64, attached: false },
        }));
      };
      ws.onmessage = (e) => {
        clearTimeout(timer);
        let r;
        try { r = JSON.parse(e.data); }
        catch (err) { ws.close(); return reject(new Error('Некорректный ответ NCALayer')); }
        ws.close();
        if (r.code === 'OK' && (r.responseObject || r.result)) resolve(r.responseObject || r.result);
        else reject(new Error(r.message || 'Подписание отменено или произошла ошибка'));
      };
      ws.onerror = () => {
        clearTimeout(timer);
        reject(new Error('Не удалось подключиться к NCALayer. Убедитесь что он запущен.'));
      };
    });
  }
}
window.NCALayerClient = NCALayerClient;
