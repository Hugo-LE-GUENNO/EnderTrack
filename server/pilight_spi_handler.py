# server/pilight_spi_handler.py — NeoPixel SPI control for Raspberry Pi 5
"""
NeoPixel control via SPI (GPIO10/MOSI) — compatible RPi 5.
Uses adafruit-circuitpython-neopixel-spi instead of rpi_ws281x.

Install:
    pip install adafruit-circuitpython-neopixel-spi
    sudo raspi-config → Interface Options → SPI → Enable

Wiring: DATA → GPIO10 (MOSI, pin 19), GND → GND, 5V → 5V
"""

import threading

try:
    import busio
    import board
    import adafruit_neopixel_spi
    HAS_SPI_NEOPIXEL = True
except Exception:
    HAS_SPI_NEOPIXEL = False

_lock   = threading.Lock()
_strips = {}   # { pin_key: { 'obj': NeoPixel_SPI, 'total': N } }
_lights = {}   # { id: { ...same schema as pilight_handler... } }
_next_id = 1

# Only one SPI bus on RPi (SPI0), pin_key is always 'SPI0'
_SPI_KEY = 'SPI0'


def _get_strip(total_pixels):
    """Get or create SPI NeoPixel strip, expanding if needed."""
    if not HAS_SPI_NEOPIXEL:
        return None
    if _SPI_KEY in _strips:
        strip = _strips[_SPI_KEY]
        if total_pixels > strip['total']:
            strip['obj'].deinit()
            spi = busio.SPI(board.SCLK, MOSI=board.MOSI)
            strip['obj'] = adafruit_neopixel_spi.NeoPixel_SPI(spi, total_pixels, auto_write=False)
            strip['total'] = total_pixels
        return strip['obj']
    spi = busio.SPI(board.SCLK, MOSI=board.MOSI)
    obj = adafruit_neopixel_spi.NeoPixel_SPI(spi, total_pixels, auto_write=False)
    _strips[_SPI_KEY] = {'obj': obj, 'total': total_pixels}
    return obj


def _apply_all():
    with _lock:
        strip = _strips.get(_SPI_KEY, {}).get('obj')
        if not strip:
            return
        total = _strips[_SPI_KEY]['total']
        for i in range(total):
            strip[i] = (0, 0, 0)
        for l in _lights.values():
            if l['is_on']:
                r = min(255, max(0, int(l['r'] * l['intensity'])))
                g = min(255, max(0, int(l['g'] * l['intensity'])))
                b = min(255, max(0, int(l['b'] * l['intensity'])))
                color = (r, g, b)
            else:
                color = (0, 0, 0)
            for i in range(l['start'], min(l['end'], total)):
                strip[i] = color
        try:
            strip.show()
        except Exception:
            pass


def _serialize(l):
    return {k: l[k] for k in ('id', 'name', 'pin', 'total_pixels', 'start', 'end', 'r', 'g', 'b', 'intensity', 'is_on')}


def _find(lid):
    if lid is not None:
        try:
            return _lights.get(int(lid))
        except (ValueError, TypeError):
            pass
    if len(_lights) == 1:
        return list(_lights.values())[0]
    return None


def register_routes(app):
    from flask import request, jsonify
    global _next_id

    @app.route('/api/light/status')
    def _light_status():
        return jsonify({
            'connected': HAS_SPI_NEOPIXEL,
            'backend': 'neopixel-spi' if HAS_SPI_NEOPIXEL else 'simulation',
            'lights': [_serialize(l) for l in _lights.values()]
        })

    @app.route('/api/light/add', methods=['POST'])
    def _light_add():
        global _next_id
        data = request.get_json() or {}
        total_pixels = int(data.get('total_pixels', 1))
        start = int(data.get('start', 0))
        end   = int(data.get('end', total_pixels))
        _get_strip(max(total_pixels, end))
        light = {
            'id': _next_id, 'name': data.get('name', f'Light {_next_id}'),
            'pin': 'SPI0/GPIO10', 'total_pixels': total_pixels, 'start': start, 'end': end,
            'r': int(data.get('r', 255)), 'g': int(data.get('g', 255)), 'b': int(data.get('b', 255)),
            'intensity': float(data.get('intensity', 1.0)), 'is_on': False
        }
        _lights[_next_id] = light
        _next_id += 1
        return jsonify({'success': True, 'light': _serialize(light)})

    @app.route('/api/light/remove', methods=['POST'])
    def _light_remove():
        data = request.get_json() or {}
        l = _find(data.get('id'))
        if not l:
            return jsonify({'error': 'not found'}), 404
        l['is_on'] = False
        del _lights[l['id']]
        _apply_all()
        return jsonify({'success': True})

    @app.route('/api/light/toggle', methods=['POST'])
    def _light_toggle():
        data = request.get_json() or {}
        l = _find(data.get('id'))
        if not l:
            return jsonify({'error': 'not found'}), 404
        l['is_on'] = not l['is_on']
        _apply_all()
        return jsonify({'success': True, 'is_on': l['is_on'], 'id': l['id']})

    @app.route('/api/light/on', methods=['POST'])
    def _light_on():
        data = request.get_json() or {}
        l = _find(data.get('id'))
        if not l:
            return jsonify({'error': 'not found'}), 404
        l['is_on'] = True
        if 'intensity' in data: l['intensity'] = max(0, min(1, float(data['intensity'])))
        if 'r' in data: l['r'] = min(255, max(0, int(data['r'])))
        if 'g' in data: l['g'] = min(255, max(0, int(data['g'])))
        if 'b' in data: l['b'] = min(255, max(0, int(data['b'])))
        _apply_all()
        return jsonify({'success': True, **_serialize(l)})

    @app.route('/api/light/off', methods=['POST'])
    def _light_off():
        data = request.get_json() or {}
        l = _find(data.get('id'))
        if not l:
            return jsonify({'error': 'not found'}), 404
        l['is_on'] = False
        _apply_all()
        return jsonify({'success': True, 'is_on': False, 'id': l['id']})

    @app.route('/api/light/intensity', methods=['POST'])
    def _light_intensity():
        data = request.get_json() or {}
        l = _find(data.get('id'))
        if not l or 'intensity' not in data:
            return jsonify({'error': 'id + intensity required'}), 400
        l['intensity'] = max(0, min(1, float(data['intensity'])))
        _apply_all()
        return jsonify({'success': True, 'intensity': l['intensity'], 'id': l['id']})

    @app.route('/api/light/color', methods=['POST'])
    def _light_color():
        data = request.get_json() or {}
        l = _find(data.get('id'))
        if not l:
            return jsonify({'error': 'not found'}), 404
        if 'r' in data: l['r'] = min(255, max(0, int(data['r'])))
        if 'g' in data: l['g'] = min(255, max(0, int(data['g'])))
        if 'b' in data: l['b'] = min(255, max(0, int(data['b'])))
        _apply_all()
        return jsonify({'success': True, 'r': l['r'], 'g': l['g'], 'b': l['b'], 'id': l['id']})

    @app.route('/api/light/configure', methods=['POST'])
    def _light_configure():
        data = request.get_json() or {}
        l = _find(data.get('id'))
        if not l:
            return jsonify({'error': 'not found'}), 404
        for k in ('name', 'total_pixels', 'start', 'end'):
            if k in data:
                l[k] = int(data[k]) if k != 'name' else data[k]
        _get_strip(max(l['total_pixels'], l['end']))
        _apply_all()
        return jsonify({'success': True, 'light': _serialize(l)})
