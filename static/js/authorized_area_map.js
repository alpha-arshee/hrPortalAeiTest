(() => {
    const mapElement = document.getElementById('authorized-area-map');
    const latitudeInput = document.getElementById('id_latitude');
    const longitudeInput = document.getElementById('id_longitude');
    const mapStatus = document.getElementById('authorized-area-map-status');
    const locateButton = document.getElementById('authorized-area-use-current-location');

    if (!mapElement || !latitudeInput || !longitudeInput) return;

    let map = null;
    if (window.L) {
        map = L.map(mapElement).setView([20.5937, 78.9629], 5);
        L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
            maxZoom: 19,
            attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        }).addTo(map);
    } else if (mapStatus) {
        mapStatus.textContent = 'Map could not be loaded. Enter coordinates or use your current location.';
    }

    let marker = null;

    const isValidCoordinatePair = (latitude, longitude) => (
        Number.isFinite(latitude) &&
        Number.isFinite(longitude) &&
        latitude >= -90 && latitude <= 90 &&
        longitude >= -180 && longitude <= 180
    );

    const setMarker = (latitude, longitude) => {
        if (!map) return;
        const position = [latitude, longitude];
        if (!marker) {
            marker = L.marker(position, {draggable: true}).addTo(map);
            marker.on('dragend', () => updateInputs(marker.getLatLng()));
        } else {
            marker.setLatLng(position);
        }
    };

    const updateInputs = (position) => {
        latitudeInput.value = position.lat.toFixed(6);
        longitudeInput.value = position.lng.toFixed(6);
        latitudeInput.dispatchEvent(new Event('input', {bubbles: true}));
        longitudeInput.dispatchEvent(new Event('input', {bubbles: true}));
    };

    const updateMapFromInputs = () => {
        if (!latitudeInput.value.trim() || !longitudeInput.value.trim()) return;

        const latitude = Number(latitudeInput.value);
        const longitude = Number(longitudeInput.value);
        if (!isValidCoordinatePair(latitude, longitude)) return;

        setMarker(latitude, longitude);
        if (map) map.panTo([latitude, longitude]);
    };

    if (map) {
        map.on('click', (event) => {
            setMarker(event.latlng.lat, event.latlng.lng);
            updateInputs(event.latlng);
            map.panTo(event.latlng);
        });
    }

    latitudeInput.addEventListener('input', updateMapFromInputs);
    longitudeInput.addEventListener('input', updateMapFromInputs);

    if (locateButton) {
        locateButton.addEventListener('click', () => {
            if (!navigator.geolocation) {
                if (mapStatus) mapStatus.textContent = 'Your browser does not support location access.';
                return;
            }

            locateButton.disabled = true;
            if (mapStatus) mapStatus.textContent = 'Waiting for browser location permission...';
            navigator.geolocation.getCurrentPosition(
                (position) => {
                    const coordinates = {
                        lat: position.coords.latitude,
                        lng: position.coords.longitude
                    };
                    setMarker(coordinates.lat, coordinates.lng);
                    if (map) map.setView([coordinates.lat, coordinates.lng], 16);
                    updateInputs(coordinates);
                    if (mapStatus) mapStatus.textContent = 'Current location selected.';
                    locateButton.disabled = false;
                },
                (error) => {
                    const messages = {
                        1: 'Location permission was denied. Allow access in your browser settings.',
                        2: 'Your current location is unavailable.',
                        3: 'Location request timed out. Try again.'
                    };
                    if (mapStatus) {
                        mapStatus.textContent = messages[error.code] || 'Unable to get your current location.';
                    }
                    locateButton.disabled = false;
                },
                {enableHighAccuracy: true, timeout: 15000, maximumAge: 60000}
            );
        });
    }

    const initialLatitude = Number(latitudeInput.value);
    const initialLongitude = Number(longitudeInput.value);
    if (
        latitudeInput.value.trim() &&
        longitudeInput.value.trim() &&
        isValidCoordinatePair(initialLatitude, initialLongitude)
    ) {
        setMarker(initialLatitude, initialLongitude);
        if (map) map.setView([initialLatitude, initialLongitude], 16);
    }
})();
