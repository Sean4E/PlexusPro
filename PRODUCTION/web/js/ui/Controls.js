/**
 * PlexusPro UI Controls
 * =====================
 * Dynamic control panel generation and management.
 */

export class Controls {
    constructor(container, onChange) {
        this.container = container;
        this.onChange = onChange || (() => {});
        this.sections = {};
        this.inputs = {};
        this.values = {};
    }

    init(config) {
        this.container.innerHTML = '';

        for (const section of config.sections) {
            this._createSection(section);
        }
    }

    _createSection(section) {
        const sectionDiv = document.createElement('div');
        sectionDiv.className = 'control-section';
        sectionDiv.dataset.section = section.id;

        // Header
        const header = document.createElement('div');
        header.className = 'section-header';
        header.innerHTML = `
            <span class="section-title">${section.title}</span>
            <span class="section-toggle">-</span>
        `;
        header.onclick = () => this._toggleSection(section.id);
        sectionDiv.appendChild(header);

        // Content
        const content = document.createElement('div');
        content.className = 'section-content';
        content.id = `section-${section.id}`;

        for (const control of section.controls) {
            const controlEl = this._createControl(control);
            content.appendChild(controlEl);
        }

        sectionDiv.appendChild(content);
        this.container.appendChild(sectionDiv);
        this.sections[section.id] = { div: sectionDiv, content };
    }

    _createControl(control) {
        const wrapper = document.createElement('div');
        wrapper.className = `control-row control-${control.type}`;

        switch (control.type) {
            case 'slider':
                wrapper.innerHTML = this._sliderTemplate(control);
                this._setupSlider(wrapper, control);
                break;

            case 'select':
                wrapper.innerHTML = this._selectTemplate(control);
                this._setupSelect(wrapper, control);
                break;

            case 'checkbox':
                wrapper.innerHTML = this._checkboxTemplate(control);
                this._setupCheckbox(wrapper, control);
                break;

            case 'color':
                wrapper.innerHTML = this._colorTemplate(control);
                this._setupColor(wrapper, control);
                break;

            case 'button':
                wrapper.innerHTML = this._buttonTemplate(control);
                this._setupButton(wrapper, control);
                break;

            case 'number':
                wrapper.innerHTML = this._numberTemplate(control);
                this._setupNumber(wrapper, control);
                break;
        }

        return wrapper;
    }

    // === Templates ===

    _sliderTemplate(ctrl) {
        const value = ctrl.default ?? ctrl.min;
        return `
            <label class="control-label">${ctrl.label}</label>
            <div class="slider-container">
                <input type="range"
                    id="${ctrl.id}"
                    min="${ctrl.min}"
                    max="${ctrl.max}"
                    step="${ctrl.step || 1}"
                    value="${value}">
                <span class="slider-value" id="${ctrl.id}-value">${value}</span>
            </div>
        `;
    }

    _selectTemplate(ctrl) {
        const options = ctrl.options.map(opt =>
            `<option value="${opt.value}" ${opt.value === ctrl.default ? 'selected' : ''}>
                ${opt.label}
            </option>`
        ).join('');

        return `
            <label class="control-label">${ctrl.label}</label>
            <select id="${ctrl.id}">${options}</select>
        `;
    }

    _checkboxTemplate(ctrl) {
        return `
            <label class="checkbox-label">
                <input type="checkbox" id="${ctrl.id}" ${ctrl.default ? 'checked' : ''}>
                <span>${ctrl.label}</span>
            </label>
        `;
    }

    _colorTemplate(ctrl) {
        return `
            <label class="control-label">${ctrl.label}</label>
            <input type="color" id="${ctrl.id}" value="${ctrl.default || '#00f0ff'}">
        `;
    }

    _buttonTemplate(ctrl) {
        return `
            <button id="${ctrl.id}" class="control-button ${ctrl.variant || ''}">
                ${ctrl.label}
            </button>
        `;
    }

    _numberTemplate(ctrl) {
        const value = ctrl.default ?? ctrl.min;
        return `
            <label class="control-label">${ctrl.label}</label>
            <input type="number"
                id="${ctrl.id}"
                min="${ctrl.min}"
                max="${ctrl.max}"
                step="${ctrl.step || 1}"
                value="${value}">
        `;
    }

    // === Setup ===

    _setupSlider(wrapper, ctrl) {
        const input = wrapper.querySelector('input');
        const valueDisplay = wrapper.querySelector('.slider-value');

        this.inputs[ctrl.id] = input;
        this.values[ctrl.id] = parseFloat(input.value);

        input.addEventListener('input', () => {
            const value = parseFloat(input.value);
            this.values[ctrl.id] = value;
            valueDisplay.textContent = ctrl.format ? ctrl.format(value) : value;
            this.onChange(ctrl.id, value, ctrl.param);
        });
    }

    _setupSelect(wrapper, ctrl) {
        const input = wrapper.querySelector('select');

        this.inputs[ctrl.id] = input;
        this.values[ctrl.id] = input.value;

        input.addEventListener('change', () => {
            this.values[ctrl.id] = input.value;
            this.onChange(ctrl.id, input.value, ctrl.param);
        });
    }

    _setupCheckbox(wrapper, ctrl) {
        const input = wrapper.querySelector('input');

        this.inputs[ctrl.id] = input;
        this.values[ctrl.id] = input.checked;

        input.addEventListener('change', () => {
            this.values[ctrl.id] = input.checked;
            this.onChange(ctrl.id, input.checked, ctrl.param);
        });
    }

    _setupColor(wrapper, ctrl) {
        const input = wrapper.querySelector('input');

        this.inputs[ctrl.id] = input;
        this.values[ctrl.id] = input.value;

        input.addEventListener('input', () => {
            this.values[ctrl.id] = input.value;
            this.onChange(ctrl.id, input.value, ctrl.param);
        });
    }

    _setupButton(wrapper, ctrl) {
        const button = wrapper.querySelector('button');
        this.inputs[ctrl.id] = button;

        button.addEventListener('click', () => {
            this.onChange(ctrl.id, true, ctrl.action);
        });
    }

    _setupNumber(wrapper, ctrl) {
        const input = wrapper.querySelector('input');

        this.inputs[ctrl.id] = input;
        this.values[ctrl.id] = parseFloat(input.value);

        input.addEventListener('change', () => {
            const value = parseFloat(input.value);
            this.values[ctrl.id] = value;
            this.onChange(ctrl.id, value, ctrl.param);
        });
    }

    // === Public Methods ===

    setValue(id, value, silent = false) {
        const input = this.inputs[id];
        if (!input) return;

        if (input.type === 'checkbox') {
            input.checked = value;
        } else {
            input.value = value;
        }

        this.values[id] = value;

        // Update value display for sliders
        const valueDisplay = document.getElementById(`${id}-value`);
        if (valueDisplay) {
            valueDisplay.textContent = value;
        }

        if (!silent) {
            this.onChange(id, value);
        }
    }

    getValue(id) {
        return this.values[id];
    }

    getAllValues() {
        return { ...this.values };
    }

    setValues(values, silent = true) {
        for (const [id, value] of Object.entries(values)) {
            this.setValue(id, value, silent);
        }
    }

    setEnabled(id, enabled) {
        const input = this.inputs[id];
        if (input) {
            input.disabled = !enabled;
        }
    }

    _toggleSection(sectionId) {
        const section = this.sections[sectionId];
        if (!section) return;

        const content = section.content;
        const toggle = section.div.querySelector('.section-toggle');

        if (content.style.display === 'none') {
            content.style.display = 'block';
            toggle.textContent = '-';
        } else {
            content.style.display = 'none';
            toggle.textContent = '+';
        }
    }

    collapseSection(sectionId) {
        const section = this.sections[sectionId];
        if (section) {
            section.content.style.display = 'none';
            section.div.querySelector('.section-toggle').textContent = '+';
        }
    }

    expandSection(sectionId) {
        const section = this.sections[sectionId];
        if (section) {
            section.content.style.display = 'block';
            section.div.querySelector('.section-toggle').textContent = '-';
        }
    }
}

// Control configuration for PlexusPro
export const PLEXUS_CONTROLS_CONFIG = {
    sections: [
        {
            id: 'source',
            title: 'Source',
            controls: [
                {
                    id: 'shape',
                    type: 'select',
                    label: 'Shape',
                    param: 'shape',
                    default: 'sphere',
                    options: [
                        { value: 'cube', label: 'Cube' },
                        { value: 'sphere', label: 'Sphere' },
                        { value: 'grid', label: 'Grid' },
                        { value: 'torus', label: 'Torus' },
                        { value: 'cylinder', label: 'Cylinder' },
                        { value: 'helix', label: 'Helix' },
                        { value: 'spiral', label: 'Spiral' },
                        { value: 'wave', label: 'Wave' }
                    ]
                },
                {
                    id: 'distribution',
                    type: 'select',
                    label: 'Distribution',
                    param: 'distribution',
                    default: 'random',
                    options: [
                        { value: 'random', label: 'Random' },
                        { value: 'uniform', label: 'Uniform' },
                        { value: 'surface', label: 'Surface' }
                    ]
                },
                {
                    id: 'pointCount',
                    type: 'slider',
                    label: 'Points',
                    param: 'pointCount',
                    min: 3,
                    max: 500,
                    default: 50
                },
                {
                    id: 'size',
                    type: 'slider',
                    label: 'Size',
                    param: 'size',
                    min: 1,
                    max: 20,
                    step: 0.1,
                    default: 5
                },
                {
                    id: 'seed',
                    type: 'slider',
                    label: 'Seed',
                    param: 'seed',
                    min: 0,
                    max: 1000,
                    default: 0
                }
            ]
        },
        {
            id: 'connections',
            title: 'Connections',
            controls: [
                {
                    id: 'connectionMode',
                    type: 'select',
                    label: 'Mode',
                    param: 'connectionMode',
                    default: 'distance',
                    options: [
                        { value: 'distance', label: 'Distance' },
                        { value: 'nearest', label: 'Nearest N' },
                        { value: 'delaunay', label: 'Delaunay' }
                    ]
                },
                {
                    id: 'maxDistance',
                    type: 'slider',
                    label: 'Max Distance',
                    param: 'maxDistance',
                    min: 0.1,
                    max: 10,
                    step: 0.1,
                    default: 2
                },
                {
                    id: 'minDistance',
                    type: 'slider',
                    label: 'Min Distance',
                    param: 'minDistance',
                    min: 0,
                    max: 5,
                    step: 0.1,
                    default: 0
                },
                {
                    id: 'nearestCount',
                    type: 'slider',
                    label: 'Nearest Count',
                    param: 'nearestCount',
                    min: 1,
                    max: 10,
                    default: 3
                },
                {
                    id: 'probability',
                    type: 'slider',
                    label: 'Probability',
                    param: 'probability',
                    min: 0,
                    max: 1,
                    step: 0.01,
                    default: 1
                }
            ]
        },
        {
            id: 'points',
            title: 'Points',
            controls: [
                {
                    id: 'enablePoints',
                    type: 'checkbox',
                    label: 'Enable Points',
                    param: 'enablePoints',
                    default: true
                },
                {
                    id: 'pointSize',
                    type: 'slider',
                    label: 'Size',
                    param: 'pointSize',
                    min: 0.01,
                    max: 0.5,
                    step: 0.01,
                    default: 0.08
                },
                {
                    id: 'pointColor',
                    type: 'color',
                    label: 'Color',
                    param: 'pointColor',
                    default: '#00f0ff'
                },
                {
                    id: 'pointEmission',
                    type: 'slider',
                    label: 'Emission',
                    param: 'pointEmission',
                    min: 0,
                    max: 5,
                    step: 0.1,
                    default: 0.8
                }
            ]
        },
        {
            id: 'lines',
            title: 'Lines',
            controls: [
                {
                    id: 'enableLines',
                    type: 'checkbox',
                    label: 'Enable Lines',
                    param: 'enableLines',
                    default: true
                },
                {
                    id: 'lineWidth',
                    type: 'slider',
                    label: 'Width',
                    param: 'lineWidth',
                    min: 0.001,
                    max: 0.1,
                    step: 0.001,
                    default: 0.01
                },
                {
                    id: 'lineColor',
                    type: 'color',
                    label: 'Color',
                    param: 'lineColor',
                    default: '#00f0ff'
                },
                {
                    id: 'lineEmission',
                    type: 'slider',
                    label: 'Emission',
                    param: 'lineEmission',
                    min: 0,
                    max: 2,
                    step: 0.1,
                    default: 0.3
                },
                {
                    id: 'lineOpacity',
                    type: 'slider',
                    label: 'Opacity',
                    param: 'lineOpacity',
                    min: 0,
                    max: 1,
                    step: 0.01,
                    default: 0.5
                }
            ]
        },
        {
            id: 'triangles',
            title: 'Triangles',
            controls: [
                {
                    id: 'enableTriangles',
                    type: 'checkbox',
                    label: 'Enable Triangles',
                    param: 'enableTriangles',
                    default: false
                },
                {
                    id: 'triangleMaxEdge',
                    type: 'slider',
                    label: 'Max Edge',
                    param: 'triangleMaxEdge',
                    min: 0.5,
                    max: 10,
                    step: 0.1,
                    default: 2.5
                },
                {
                    id: 'triangleColor',
                    type: 'color',
                    label: 'Color',
                    param: 'triangleColor',
                    default: '#3366ff'
                },
                {
                    id: 'triangleOpacity',
                    type: 'slider',
                    label: 'Opacity',
                    param: 'triangleOpacity',
                    min: 0,
                    max: 0.5,
                    step: 0.01,
                    default: 0.15
                }
            ]
        },
        {
            id: 'sync',
            title: 'Blender Sync',
            controls: [
                {
                    id: 'connectBtn',
                    type: 'button',
                    label: 'Connect to Blender',
                    action: 'connect'
                },
                {
                    id: 'syncBtn',
                    type: 'button',
                    label: 'Sync Now',
                    action: 'sync'
                }
            ]
        },
        {
            id: 'edit',
            title: 'Edit Mode',
            controls: [
                {
                    id: 'editMode',
                    type: 'checkbox',
                    label: 'Enable Edit Mode',
                    param: 'editMode',
                    default: false
                },
                {
                    id: 'resetPointsBtn',
                    type: 'button',
                    label: 'Reset All Points',
                    action: 'resetPoints',
                    variant: 'secondary'
                }
            ]
        }
    ]
};

export default Controls;
