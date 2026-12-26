// Streamlined WebRTC Peer for Pollen Microduck mediad (webrtcsink signalling + JSON-RPC 2.0)
async ({host, serial, signal_port, state_hz = 10, frame_max_side = 768}) => {
  const pc = new RTCPeerConnection({iceServers: []});
  const ws = new WebSocket(`ws://${host}:${signal_port}`);
  const pending = new Map();
  let nextId = 0;
  let sessionId = null;
  let channel = null;
  let started = false;
  let closed = false;
  let video = null;

  const emit = (event) => window.__duckPeerEmit(event).catch(() => {});

  const fail = (err) => {
    if (closed) return;
    const message = String(err?.message || err);
    emit({kind: 'disconnected', error: message});
  };

  const sendSignal = (msg) => {
    if (closed || ws.readyState !== WebSocket.OPEN) {
      throw new Error('Signalling WebSocket unavailable');
    }
    ws.send(JSON.stringify(msg));
  };

  const rpc = (method, params = {}, timeout = 3000) => new Promise((resolve, reject) => {
    if (closed || !channel || channel.readyState !== 'open') {
      return reject(new Error('WebRTC control data channel is not open'));
    }
    const id = ++nextId;
    const timer = setTimeout(() => {
      pending.delete(id);
      reject(new Error(`RPC ${method} timed out`));
    }, timeout);
    pending.set(id, {resolve, reject, timer});
    try {
      channel.send(JSON.stringify({jsonrpc: '2.0', id, method, params}));
    } catch (err) {
      clearTimeout(timer);
      pending.delete(id);
      reject(err);
    }
  });

  const attachChannel = (dc) => {
    channel = dc;
    dc.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.id && pending.has(msg.id)) {
          const entry = pending.get(msg.id);
          pending.delete(msg.id);
          clearTimeout(entry.timer);
          if (msg.error) entry.reject(new Error(msg.error.message || JSON.stringify(msg.error)));
          else entry.resolve(msg.result);
          return;
        }
        if (msg.method === 'robot.state') {
          emit({kind: 'telemetry', state: msg.params, received_ms: Date.now()});
        } else if (msg.method === 'tof.frame') {
          emit({kind: 'tof_frame', frame: msg.params, received_ms: Date.now()});
        }
      } catch (_) {}
    };
    dc.onopen = async () => {
      emit({kind: 'channel_open'});
      try {
        await rpc('robot.subscribe', {hz: state_hz}, 3000);
      } catch (e) {
        emit({kind: 'warn', error: `robot.subscribe failed: ${e.message}`});
      }
      try {
        await rpc('tof.stream', {}, 3000);
      } catch (e) {
        emit({kind: 'warn', error: `tof.stream failed: ${e.message}`});
      }
      try {
        const [health, policies] = await Promise.all([
          rpc('robot.health', {}, 3000),
          rpc('robot.policies', {}, 3000),
        ]);
        emit({kind: 'health', health, policies});
      } catch (_) {}
    };
    dc.onclose = () => fail('Control channel closed');
  };

  pc.ondatachannel = (ev) => attachChannel(ev.channel);

  pc.ontrack = (ev) => {
    if (ev.track.kind !== 'video') return;
    video = document.createElement('video');
    video.muted = true;
    video.playsInline = true;
    video.srcObject = ev.streams[0] || new MediaStream([ev.track]);
    video.play().catch(() => {});
    emit({kind: 'video_ready'});
  };

  pc.onicecandidate = (ev) => {
    if (!ev.candidate || !sessionId || closed) return;
    try {
      sendSignal({
        type: 'peer',
        sessionId,
        ice: {candidate: ev.candidate.candidate, sdpMLineIndex: ev.candidate.sdpMLineIndex},
      });
    } catch (_) {}
  };

  pc.onconnectionstatechange = () => {
    if (['failed', 'closed', 'disconnected'].includes(pc.connectionState)) {
      fail(`PeerConnection ${pc.connectionState}`);
    }
  };

  ws.onmessage = async (ev) => {
    try {
      const msg = JSON.parse(ev.data);
      if (msg.type === 'welcome') {
        sendSignal({type: 'list'});
      } else if (msg.type === 'list' && !started) {
        const producers = msg.producers || [];
        const match = serial
          ? producers.find((p) => p.meta?.serial === serial || p.meta?.name === serial)
          : producers[0];
        if (!match) {
          throw new Error(`Robot ${serial || '(any)'} not found in producers (${producers.length})`);
        }
        started = true;
        emit({kind: 'identity', meta: match.meta || {}});
        sendSignal({type: 'startSession', peerId: match.id});
      } else if (msg.type === 'sessionStarted') {
        sessionId = msg.sessionId;
      } else if (msg.type === 'peer' && msg.sdp) {
        await pc.setRemoteDescription(new RTCSessionDescription(msg.sdp));
        if (msg.sdp.type === 'offer') {
          const answer = await pc.createAnswer();
          await pc.setLocalDescription(answer);
          sendSignal({type: 'peer', sessionId, sdp: {type: answer.type, sdp: answer.sdp}});
        }
      } else if (msg.type === 'peer' && msg.ice && msg.ice.candidate) {
        await pc.addIceCandidate(new RTCIceCandidate(msg.ice));
      } else if (msg.type === 'error') {
        fail(msg.details || 'Signalling error');
      }
    } catch (err) {
      fail(err);
    }
  };

  ws.onerror = () => fail('Signalling WebSocket error');
  ws.onclose = () => fail('Signalling WebSocket closed');

  let captureCanvas = null;
  let captureCtx = null;

  window.__duckPeer = {
    rpc,
    captureFrame: () => {
      if (!video || !video.videoWidth || !video.videoHeight) return null;
      const w = video.videoWidth;
      const h = video.videoHeight;
      const scale = Math.min(1, frame_max_side / Math.max(w, h));
      const tw = Math.max(1, Math.round(w * scale));
      const th = Math.max(1, Math.round(h * scale));
      if (!captureCanvas || captureCanvas.width !== tw || captureCanvas.height !== th) {
        captureCanvas = document.createElement('canvas');
        captureCanvas.width = tw;
        captureCanvas.height = th;
        captureCtx = captureCanvas.getContext('2d');
      }
      captureCtx.drawImage(video, 0, 0, tw, th);
      const url = captureCanvas.toDataURL('image/jpeg', 0.75);
      return url.split(',')[1] || null;
    },
    close: () => {
      closed = true;
      try { ws.close(); } catch (_) {}
      try { pc.close(); } catch (_) {}
    },
  };
};
