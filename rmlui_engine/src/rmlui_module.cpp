#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include <pybind11/functional.h>

#include <RmlUi/Core.h>
#include <RmlUi/Core/Context.h>
#include <RmlUi/Core/Element.h>
#include <RmlUi/Core/ElementDocument.h>
#include <RmlUi/Core/EventListener.h>

#include "blender_render_interface.h"
#include "blender_system_interface.h"

#include <algorithm>
#include <cctype>
#include <memory>
#include <iostream>
#include <unordered_set>

#include <ft2build.h>
#include FT_FREETYPE_H

namespace py = pybind11;

static std::string NormalizeRmlSourceUrl(const std::string& base_url) {
    if (base_url.empty()) return base_url;
    std::string out = base_url;
    std::replace(out.begin(), out.end(), '\\', '/');
    // Rml::URL rejects Windows drive colons (e.g. C:/...) unless encoded as '|'
    // (matching Rml::StreamFile::Open; RenderManager/SVGCache/StyleSheetParser restore ':').
    if (out.find("://") == std::string::npos &&
        out.size() >= 2 &&
        std::isalpha(static_cast<unsigned char>(out[0])) &&
        out[1] == ':')
    {
        out[1] = '|';
    }
    return out;
}

static std::unique_ptr<RmlBlender::BlenderRenderInterface> g_render_interface;
static std::unique_ptr<RmlBlender::BlenderSystemInterface> g_system_interface;
static bool g_is_initialised = false;

class PyEventListener : public Rml::EventListener {
public:
    explicit PyEventListener(py::function callback) : m_callback(std::move(callback)) {}
    ~PyEventListener() override = default;

    void ProcessEvent(Rml::Event& event) override {
        py::gil_scoped_acquire acquire;
        try {
            m_callback(event.GetType());
        } catch (const py::error_already_set& e) {
            std::cerr << "[RmlUi Python Error] " << e.what() << std::endl;
        }
    }

    void OnDetach(Rml::Element* /*element*/) override {
        delete this;
    }

private:
    py::function m_callback;
};

class ElementWrapper {
public:
    explicit ElementWrapper(Rml::Element* element) : m_element(element) {}

    bool is_valid() const { return g_is_initialised && (m_element != nullptr); }

    void set_inner_rml(const std::string& rml) {
        if (m_element) m_element->SetInnerRML(rml);
    }

    std::string get_inner_rml() const {
        return m_element ? m_element->GetInnerRML() : "";
    }

    void set_property(const std::string& name, const std::string& value) {
        if (m_element) m_element->SetProperty(name, value);
    }

    std::string get_property(const std::string& name) const {
        if (!m_element) return "";
        const auto* prop = m_element->GetProperty(name);
        return prop ? prop->ToString() : "";
    }

    void set_attribute(const std::string& name, const std::string& value) {
        if (m_element) m_element->SetAttribute(name, value);
    }

    std::string get_attribute(const std::string& name) const {
        return m_element ? m_element->GetAttribute<Rml::String>(name, "") : "";
    }

    float get_absolute_left() const {
        return m_element ? m_element->GetAbsoluteLeft() : 0.0f;
    }

    float get_absolute_top() const {
        return m_element ? m_element->GetAbsoluteTop() : 0.0f;
    }

    float get_offset_width() const {
        return m_element ? m_element->GetOffsetWidth() : 0.0f;
    }

    float get_offset_height() const {
        return m_element ? m_element->GetOffsetHeight() : 0.0f;
    }

    void add_event_listener(const std::string& event, py::function callback) {
        if (!m_element) return;
        auto* listener = new PyEventListener(std::move(callback));
        m_element->AddEventListener(event, listener, false);
    }

    Rml::Element* raw() const { return m_element; }

private:
    Rml::Element* m_element;
};

class DocumentWrapper {
public:
    explicit DocumentWrapper(Rml::ElementDocument* doc) : m_doc(doc) {}

    bool is_valid() const { return g_is_initialised && (m_doc != nullptr); }

    void show() {
        if (m_doc) m_doc->Show();
    }

    void hide() {
        if (m_doc) m_doc->Hide();
    }

    void close() {
        if (g_is_initialised && m_doc) {
            m_doc->Close();
        }
        m_doc = nullptr;
    }

    ElementWrapper get_element_by_id(const std::string& id) {
        if (!m_doc) return ElementWrapper(nullptr);
        return ElementWrapper(m_doc->GetElementById(id));
    }

    bool set_property(const std::string& name, const std::string& value) {
        if (!m_doc) return false;
        return m_doc->SetProperty(name, value);
    }

    std::string get_property(const std::string& name) const {
        if (!m_doc) return "";
        const auto* prop = m_doc->GetProperty(name);
        return prop ? prop->ToString() : "";
    }

    void set_class(const std::string& name, bool activate) {
        if (m_doc) m_doc->SetClass(name, activate);
    }

    Rml::ElementDocument* raw() const { return m_doc; }

private:
    Rml::ElementDocument* m_doc;
};

class ContextWrapper {
public:
    explicit ContextWrapper(Rml::Context* context) : m_context(context) {}

    bool is_valid() const { return g_is_initialised && (m_context != nullptr); }

    void set_dimensions(int width, int height) {
        if (m_context) {
            m_context->SetDimensions(Rml::Vector2i(width, height));
        }
    }

    void set_dp_ratio(float dp_ratio) {
        if (m_context && dp_ratio > 0.0f) {
            m_context->SetDensityIndependentPixelRatio(dp_ratio);
        }
    }

    float get_dp_ratio() const {
        return m_context ? m_context->GetDensityIndependentPixelRatio() : 1.0f;
    }

    void activate_theme(const std::string& theme_name, bool activate) {
        if (m_context) m_context->ActivateTheme(theme_name, activate);
    }

    bool is_theme_active(const std::string& theme_name) const {
        return m_context ? m_context->IsThemeActive(theme_name) : false;
    }

    DocumentWrapper load_document_from_file(const std::string& path) {
        if (!m_context) return DocumentWrapper(nullptr);
        Rml::ElementDocument* doc = m_context->LoadDocument(path);
        return DocumentWrapper(doc);
    }

    DocumentWrapper load_document_from_string(const std::string& rml_content, const std::string& base_url = "") {
        if (!m_context) return DocumentWrapper(nullptr);
        Rml::ElementDocument* doc = m_context->LoadDocumentFromMemory(rml_content, NormalizeRmlSourceUrl(base_url));
        return DocumentWrapper(doc);
    }

    void update() {
        if (m_context) {
            m_context->Update();
        }
    }

    void render() {
        if (m_context && g_render_interface) {
            g_render_interface->BeginFrame();
            m_context->Render();
            g_render_interface->EndFrame();
        }
    }

    // Geometry extraction for Blender GPU
    py::bytes get_raw_vertex_bytes() const {
        if (!g_render_interface) return py::bytes("");
        const auto& verts = g_render_interface->GetVertices();
        return py::bytes(reinterpret_cast<const char*>(verts.data()), verts.size() * sizeof(RmlBlender::GpuVertex));
    }

    std::vector<float> get_vertices_flat() const {
        if (!g_render_interface) return {};
        const auto& verts = g_render_interface->GetVertices();
        std::vector<float> flat;
        flat.reserve(verts.size() * 8);
        for (const auto& v : verts) {
            flat.push_back(v.x);
            flat.push_back(v.y);
            flat.push_back(v.u);
            flat.push_back(v.v);
            flat.push_back(v.r / 255.0f);
            flat.push_back(v.g / 255.0f);
            flat.push_back(v.b / 255.0f);
            flat.push_back(v.a / 255.0f);
        }
        return flat;
    }

    py::bytes get_raw_index_bytes() const {
        if (!g_render_interface) return py::bytes("");
        const auto& inds = g_render_interface->GetIndices();
        return py::bytes(reinterpret_cast<const char*>(inds.data()), inds.size() * sizeof(uint32_t));
    }

    std::vector<uint32_t> get_indices() const {
        if (!g_render_interface) return {};
        return g_render_interface->GetIndices();
    }

    py::list get_batches() const {
        py::list py_batches;
        if (!g_render_interface) return py_batches;

        for (const auto& b : g_render_interface->GetBatches()) {
            py::dict dict;
            dict["index_offset"] = b.index_offset;
            dict["num_indices"] = b.num_indices;
            dict["texture_handle"] = b.texture_handle;
            dict["scissor_enabled"] = b.scissor_enabled;
            dict["scissor"] = py::make_tuple(b.scissor.x, b.scissor.y, b.scissor.width, b.scissor.height);
            py_batches.append(dict);
        }
        return py_batches;
    }

    py::list get_render_commands() const {
        py::list py_cmds;
        if (!g_render_interface) return py_cmds;

        for (const auto& c : g_render_interface->GetCommands()) {
            py::dict d;
            d["type"] = static_cast<int>(c.type);
            d["index_offset"] = c.index_offset;
            d["num_indices"] = c.num_indices;
            d["texture_handle"] = c.texture_handle;
            d["scissor_enabled"] = c.scissor_enabled;
            d["scissor"] = py::make_tuple(c.scissor.x, c.scissor.y, c.scissor.width, c.scissor.height);
            d["clip_mask_enabled"] = c.clip_mask_enabled;
            d["clip_op"] = c.clip_op;
            d["layer_id"] = c.layer_id;
            d["src_layer"] = c.src_layer;
            d["dst_layer"] = c.dst_layer;
            d["blend_mode"] = c.blend_mode;

            if (c.type == RmlBlender::RenderCommandType::DrawShader) {
                py::dict sd;
                sd["type"] = static_cast<int>(c.shader.type);
                sd["gradient_func"] = static_cast<int>(c.shader.gradient_func);
                sd["p"] = py::make_tuple(c.shader.px, c.shader.py);
                sd["v"] = py::make_tuple(c.shader.vx, c.shader.vy);
                sd["stop_positions"] = c.shader.stop_positions;
                sd["stop_colors"] = c.shader.stop_colors;
                sd["dimensions"] = py::make_tuple(c.shader.dim_x, c.shader.dim_y);
                sd["elapsed_time"] = c.shader.elapsed_time;
                d["shader"] = sd;
            }

            if (c.type == RmlBlender::RenderCommandType::CompositeLayers) {
                py::list fl;
                for (const auto& f : c.filters) {
                    py::dict fd;
                    fd["type"] = static_cast<int>(f.type);
                    fd["value"] = f.value;
                    fd["offset"] = py::make_tuple(f.offset_x, f.offset_y);
                    fd["color"] = py::make_tuple(f.color[0], f.color[1], f.color[2], f.color[3]);
                    py::list mat_list;
                    for (int i = 0; i < 16; ++i) {
                        mat_list.append(f.color_matrix[i]);
                    }
                    fd["color_matrix"] = mat_list;
                    fl.append(fd);
                }
                d["filters"] = fl;
            }

            py_cmds.append(d);
        }
        return py_cmds;
    }

    uint64_t get_frame_hash() const {
        if (!g_render_interface) return 0;
        return g_render_interface->GetFrameHash();
    }

    py::list get_pending_textures() {
        py::list py_textures;
        if (!g_render_interface) return py_textures;

        auto pending = g_render_interface->ConsumePendingTextures();
        for (const auto& t : pending) {
            py::dict dict;
            dict["handle"] = t.handle;
            dict["width"] = t.width;
            dict["height"] = t.height;
            dict["linear_filter"] = t.linear_filter;
            dict["pixels"] = py::bytes(reinterpret_cast<const char*>(t.pixels.data()), t.pixels.size());
            py_textures.append(dict);
        }
        return py_textures;
    }

    std::vector<uintptr_t> get_released_textures() {
        if (!g_render_interface) return {};
        return g_render_interface->ConsumeReleasedTextures();
    }

    // Input processing
    void process_mouse_move(int x, int y) {
        if (m_context) m_context->ProcessMouseMove(x, y, 0);
    }

    void process_mouse_down(int button_index) {
        if (m_context) m_context->ProcessMouseButtonDown(button_index, 0);
    }

    void process_mouse_up(int button_index) {
        if (m_context) m_context->ProcessMouseButtonUp(button_index, 0);
    }

    void process_mouse_wheel(float delta_y) {
        if (m_context) m_context->ProcessMouseWheel(Rml::Vector2f(0.0f, -delta_y), 0);
    }

    void process_text_input(const std::string& text) {
        if (m_context) {
            for (char c : text) {
                m_context->ProcessTextInput(static_cast<Rml::Character>(c));
            }
        }
    }

    bool process_mouse_leave() {
        if (m_context) return m_context->ProcessMouseLeave();
        return true;
    }

    std::string get_mouse_cursor() const {
        return g_system_interface ? g_system_interface->GetMouseCursor() : "";
    }

private:
    Rml::Context* m_context;
};

bool initialize() {
    if (g_is_initialised) return true;

    g_render_interface = std::make_unique<RmlBlender::BlenderRenderInterface>();
    g_system_interface = std::make_unique<RmlBlender::BlenderSystemInterface>();

    Rml::SetRenderInterface(g_render_interface.get());
    Rml::SetSystemInterface(g_system_interface.get());

    if (!Rml::Initialise()) {
        return false;
    }

    g_is_initialised = true;
    return true;
}

static std::vector<std::string> g_context_names;
static std::vector<std::unique_ptr<std::vector<Rml::byte>>> g_font_memory_buffers;
static std::unordered_set<std::string> g_loaded_font_families;

static std::string ToLowerAscii(const std::string& s) {
    std::string out = s;
    for (char& ch : out) {
        ch = static_cast<char>(std::tolower(static_cast<unsigned char>(ch)));
    }
    return out;
}

static std::string NormalizeFontPath(const std::string& path) {
    std::string out = path;
    std::replace(out.begin(), out.end(), '\\', '/');
    return out;
}

static Rml::Style::FontStyle ParseFontStyle(const std::string& style) {
    const std::string low = ToLowerAscii(style);
    if (low == "italic" || low == "oblique") {
        return Rml::Style::FontStyle::Italic;
    }
    return Rml::Style::FontStyle::Normal;
}

static Rml::Style::FontWeight ParseFontWeight(int weight) {
    if (weight <= 0) {
        return Rml::Style::FontWeight::Auto;
    }
    const int clamped = std::max(1, std::min(1000, weight));
    return static_cast<Rml::Style::FontWeight>(clamped);
}

static std::string ProbeFontFamilyFromFile(const std::string& path, int face_index) {
    FT_Library ft = nullptr;
    if (FT_Init_FreeType(&ft) != 0 || !ft) {
        return "";
    }
    FT_Face face = nullptr;
    std::string family;
    if (FT_New_Face(ft, path.c_str(), static_cast<FT_Long>(face_index), &face) == 0 && face) {
        if (face->family_name) {
            family = face->family_name;
        }
        FT_Done_Face(face);
    }
    FT_Done_FreeType(ft);
    return family;
}

void shutdown() {
    if (!g_is_initialised) return;
    g_is_initialised = false;
    if (g_render_interface) {
        g_render_interface->ClearMemoryTextures();
    }
    if (g_system_interface) {
        g_system_interface->ResetMouseCursor();
    }
    Rml::Shutdown();
    g_font_memory_buffers.clear();
    g_loaded_font_families.clear();
    g_context_names.clear();
}

std::string get_mouse_cursor() {
    return g_system_interface ? g_system_interface->GetMouseCursor() : "";
}

bool register_memory_texture(const std::string& name, int width, int height, py::bytes rgba_bytes, bool premultiply = true) {
    if (!g_is_initialised) {
        if (!initialize()) return false;
    }
    if (!g_render_interface) return false;
    py::buffer_info info(py::buffer(rgba_bytes).request());
    return g_render_interface->RegisterMemoryTexture(
        name,
        width,
        height,
        static_cast<const uint8_t*>(info.ptr),
        static_cast<size_t>(info.size),
        premultiply
    );
}

void unregister_memory_texture(const std::string& name) {
    if (g_is_initialised && g_render_interface) {
        g_render_interface->UnregisterMemoryTexture(name);
    }
}

bool release_texture(const std::string& source) {
    if (!g_is_initialised) return false;
    return Rml::ReleaseTexture(source);
}

bool remove_context(const std::string& name) {
    if (!g_is_initialised) return false;
    auto it = std::find(g_context_names.begin(), g_context_names.end(), name);
    if (it != g_context_names.end()) {
        g_context_names.erase(it);
    }
    return Rml::RemoveContext(name);
}

bool load_font_face(const std::string& file_path, bool fallback_face = false, int weight = 0, int face_index = 0) {
    if (!g_is_initialised) return false;
    const std::string norm_path = NormalizeFontPath(file_path);
    const bool ok = Rml::LoadFontFace(norm_path, fallback_face, ParseFontWeight(weight), face_index);
    if (ok) {
        const std::string probed = ProbeFontFamilyFromFile(norm_path, face_index);
        if (!probed.empty()) {
            g_loaded_font_families.insert(ToLowerAscii(probed));
        }
    }
    return ok;
}

bool load_font_face_as(
    const std::string& file_path,
    const std::string& family,
    const std::string& style = "normal",
    int weight = 0,
    bool fallback_face = false,
    int face_index = 0)
{
    if (!g_is_initialised || family.empty()) return false;
    const std::string norm_path = NormalizeFontPath(file_path);
    const bool ok = Rml::LoadFontFace(
        norm_path,
        family,
        ParseFontStyle(style),
        ParseFontWeight(weight),
        fallback_face,
        face_index
    );
    if (ok) {
        g_loaded_font_families.insert(ToLowerAscii(family));
    }
    return ok;
}

bool load_font_face_from_memory(
    py::bytes font_bytes,
    const std::string& family,
    const std::string& style = "normal",
    int weight = 0,
    bool fallback_face = false,
    int face_index = 0)
{
    if (!g_is_initialised || family.empty()) return false;
    py::buffer_info info(py::buffer(font_bytes).request());
    if (!info.ptr || info.size <= 0) return false;

    const auto* raw = static_cast<const Rml::byte*>(info.ptr);
    auto buf = std::make_unique<std::vector<Rml::byte>>(raw, raw + info.size);
    Rml::Span<const Rml::byte> span(buf->data(), buf->size());
    g_font_memory_buffers.push_back(std::move(buf));

    const bool ok = Rml::LoadFontFace(
        span,
        family,
        ParseFontStyle(style),
        ParseFontWeight(weight),
        fallback_face,
        face_index
    );
    if (!ok) {
        g_font_memory_buffers.pop_back();
        return false;
    }
    g_loaded_font_families.insert(ToLowerAscii(family));
    return true;
}

std::vector<std::string> get_loaded_font_families() {
    std::vector<std::string> out(g_loaded_font_families.begin(), g_loaded_font_families.end());
    std::sort(out.begin(), out.end());
    return out;
}

void release_font_resources() {
    if (g_is_initialised) {
        Rml::ReleaseFontResources();
    }
}

ContextWrapper create_context(const std::string& name, int width, int height) {
    if (!g_is_initialised) {
        initialize();
    }
    Rml::Context* ctx = Rml::CreateContext(name, Rml::Vector2i(width, height));
    g_context_names.push_back(name);
    return ContextWrapper(ctx);
}

PYBIND11_MODULE(rmlui_engine, m) {
    m.doc() = "RmlUi GPU HTML/CSS UI Engine for Blender blendcss";

    m.def("initialize", &initialize, "Initialize RmlUi engine");
    m.def("shutdown", &shutdown, "Shutdown RmlUi engine");
    m.def("remove_context", &remove_context, py::arg("name"), "Remove and destroy an isolated UI context");
    m.def("load_font_face", &load_font_face, py::arg("file_path"), py::arg("fallback_face") = false, py::arg("weight") = 0, py::arg("face_index") = 0, "Load a TrueType/OpenType/WOFF2 font");
    m.def("load_font_face_as", &load_font_face_as, py::arg("file_path"), py::arg("family"), py::arg("style") = "normal", py::arg("weight") = 0, py::arg("fallback_face") = false, py::arg("face_index") = 0, "Load a font file under an explicit CSS family, style, and weight");
    m.def("load_font_face_from_memory", &load_font_face_from_memory, py::arg("font_bytes"), py::arg("family"), py::arg("style") = "normal", py::arg("weight") = 0, py::arg("fallback_face") = false, py::arg("face_index") = 0, "Load a font from raw bytes in memory");
    m.def("get_loaded_font_families", &get_loaded_font_families, "Return sorted list of loaded font family names");
    m.def("release_font_resources", &release_font_resources, "Release cached font textures and glyphs");
    m.def("create_context", &create_context, py::arg("name"), py::arg("width"), py::arg("height"), "Create an isolated UI context");
    m.def("register_memory_texture", &register_memory_texture, py::arg("name"), py::arg("width"), py::arg("height"), py::arg("rgba_bytes"), py::arg("premultiply") = true, "Register or update an in-memory RGBA8 texture");
    m.def("unregister_memory_texture", &unregister_memory_texture, py::arg("name"), "Unregister an in-memory texture");
    m.def("release_texture", &release_texture, py::arg("source"), "Release a cached RmlUi texture by source name");
    m.def("get_mouse_cursor", &get_mouse_cursor, "Return active CSS cursor name reported by RmlUi");

    py::class_<ElementWrapper>(m, "RmlElement")
        .def("is_valid", &ElementWrapper::is_valid)
        .def("set_inner_rml", &ElementWrapper::set_inner_rml)
        .def("get_inner_rml", &ElementWrapper::get_inner_rml)
        .def("set_property", &ElementWrapper::set_property)
        .def("get_property", &ElementWrapper::get_property)
        .def("set_attribute", &ElementWrapper::set_attribute)
        .def("get_attribute", &ElementWrapper::get_attribute)
        .def("get_absolute_left", &ElementWrapper::get_absolute_left)
        .def("get_absolute_top", &ElementWrapper::get_absolute_top)
        .def("get_offset_width", &ElementWrapper::get_offset_width)
        .def("get_offset_height", &ElementWrapper::get_offset_height)
        .def("add_event_listener", &ElementWrapper::add_event_listener);

    py::class_<DocumentWrapper>(m, "RmlDocument")
        .def("is_valid", &DocumentWrapper::is_valid)
        .def("show", &DocumentWrapper::show)
        .def("hide", &DocumentWrapper::hide)
        .def("close", &DocumentWrapper::close)
        .def("get_element_by_id", &DocumentWrapper::get_element_by_id)
        .def("set_property", &DocumentWrapper::set_property)
        .def("get_property", &DocumentWrapper::get_property)
        .def("set_class", &DocumentWrapper::set_class);

    py::class_<ContextWrapper>(m, "RmlContext")
        .def("is_valid", &ContextWrapper::is_valid)
        .def("set_dimensions", &ContextWrapper::set_dimensions)
        .def("set_dp_ratio", &ContextWrapper::set_dp_ratio, py::arg("dp_ratio"))
        .def("get_dp_ratio", &ContextWrapper::get_dp_ratio)
        .def("activate_theme", &ContextWrapper::activate_theme, py::arg("theme_name"), py::arg("activate"))
        .def("is_theme_active", &ContextWrapper::is_theme_active, py::arg("theme_name"))
        .def("load_document_from_file", &ContextWrapper::load_document_from_file)
        .def("load_document_from_string", &ContextWrapper::load_document_from_string, py::arg("rml_content"), py::arg("base_url") = "")
        .def("update", &ContextWrapper::update)
        .def("render", &ContextWrapper::render)
        .def("get_raw_vertex_bytes", &ContextWrapper::get_raw_vertex_bytes)
        .def("get_raw_index_bytes", &ContextWrapper::get_raw_index_bytes)
        .def("get_vertices_flat", &ContextWrapper::get_vertices_flat)
        .def("get_indices", &ContextWrapper::get_indices)
        .def("get_batches", &ContextWrapper::get_batches)
        .def("get_render_commands", &ContextWrapper::get_render_commands)
        .def("get_frame_hash", &ContextWrapper::get_frame_hash)
        .def("get_pending_textures", &ContextWrapper::get_pending_textures)
        .def("get_released_textures", &ContextWrapper::get_released_textures)
        .def("process_mouse_move", &ContextWrapper::process_mouse_move)
        .def("process_mouse_down", &ContextWrapper::process_mouse_down)
        .def("process_mouse_up", &ContextWrapper::process_mouse_up)
        .def("process_mouse_wheel", &ContextWrapper::process_mouse_wheel)
        .def("process_text_input", &ContextWrapper::process_text_input)
        .def("process_mouse_leave", &ContextWrapper::process_mouse_leave)
        .def("get_mouse_cursor", &ContextWrapper::get_mouse_cursor);
}
