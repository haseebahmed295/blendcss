#include "blender_render_interface.h"
#include <RmlUi/Core/Core.h>
#include <RmlUi/Core/DecorationTypes.h>
#include <RmlUi/Core/FileInterface.h>
#include <RmlUi/Core/Log.h>
#include <RmlUi/Core/SystemInterface.h>
#include <RmlUi/Core/Vertex.h>
#include <algorithm>
#include <cmath>
#include <cstring>
#include <filesystem>
#include <fstream>

#define STB_IMAGE_IMPLEMENTATION
#define STBI_NO_FAILURE_STRINGS
#include "stb_image.h"

namespace RmlBlender {

static void PremultiplyRGBA(std::vector<uint8_t>& pixels) {
    const size_t total = pixels.size();
    for (size_t i = 0; i + 3 < total; i += 4) {
        const int a = pixels[i + 3];
        if (a == 255) {
            continue;
        }
        if (a == 0) {
            pixels[i + 0] = 0;
            pixels[i + 1] = 0;
            pixels[i + 2] = 0;
            continue;
        }
        pixels[i + 0] = static_cast<uint8_t>((int(pixels[i + 0]) * a + 127) / 255);
        pixels[i + 1] = static_cast<uint8_t>((int(pixels[i + 1]) * a + 127) / 255);
        pixels[i + 2] = static_cast<uint8_t>((int(pixels[i + 2]) * a + 127) / 255);
    }
}

BlenderRenderInterface::BlenderRenderInterface() = default;
BlenderRenderInterface::~BlenderRenderInterface() = default;

void BlenderRenderInterface::BeginFrame() {
    m_vertices.clear();
    m_indices.clear();
    m_batches.clear();
    m_commands.clear();
    m_scissor_enabled = false;
    m_current_scissor = {0, 0, 0, 0};
    m_clip_mask_enabled = false;
    m_layer_stack_depth = 0;
}

void BlenderRenderInterface::EndFrame() {
    // Frame complete
}

Rml::CompiledGeometryHandle BlenderRenderInterface::CompileGeometry(
    Rml::Span<const Rml::Vertex> vertices,
    Rml::Span<const int> indices)
{
    auto* geom = new CompiledGeometryData();
    geom->vertices.reserve(vertices.size());
    for (const auto& rv : vertices) {
        GpuVertex gv;
        gv.x = rv.position.x;
        gv.y = rv.position.y;
        gv.u = rv.tex_coord.x;
        gv.v = rv.tex_coord.y;
        gv.r = rv.colour.red;
        gv.g = rv.colour.green;
        gv.b = rv.colour.blue;
        gv.a = rv.colour.alpha;
        geom->vertices.push_back(gv);
    }

    geom->indices.reserve(indices.size());
    for (int idx : indices) {
        geom->indices.push_back(static_cast<uint32_t>(idx));
    }

    return reinterpret_cast<Rml::CompiledGeometryHandle>(geom);
}

void BlenderRenderInterface::AppendGeometry(
    const CompiledGeometryData* geom,
    Rml::Vector2f translation,
    bool snap_pixels,
    uint32_t& out_index_offset,
    uint32_t& out_num_indices)
{
    uint32_t base_vertex = static_cast<uint32_t>(m_vertices.size());
    out_index_offset = static_cast<uint32_t>(m_indices.size());
    out_num_indices = static_cast<uint32_t>(geom->indices.size());

    m_vertices.reserve(m_vertices.size() + geom->vertices.size());
    for (const auto& v : geom->vertices) {
        GpuVertex gv = v;
        gv.x += translation.x;
        gv.y += translation.y;
        if (snap_pixels) {
            gv.x = std::floor(gv.x + 0.5f);
            gv.y = std::floor(gv.y + 0.5f);
        }
        m_vertices.push_back(gv);
    }

    m_indices.reserve(m_indices.size() + out_num_indices);
    for (uint32_t idx : geom->indices) {
        m_indices.push_back(base_vertex + idx);
    }
}

void BlenderRenderInterface::RenderGeometry(
    Rml::CompiledGeometryHandle geometry,
    Rml::Vector2f translation,
    Rml::TextureHandle texture)
{
    if (!geometry) return;
    auto* geom = reinterpret_cast<CompiledGeometryData*>(geometry);
    if (geom->vertices.empty() || geom->indices.empty()) return;

    const bool snap_pixels = (texture != 0 && m_linear_textures.find(texture) == m_linear_textures.end());
    uint32_t base_index = 0;
    uint32_t num_indices = 0;
    AppendGeometry(geom, translation, snap_pixels, base_index, num_indices);

    auto same_scissor = [&](bool enabled, const ScissorRect& rect) {
        if (enabled != m_scissor_enabled) return false;
        if (!m_scissor_enabled) return true;
        return rect.x == m_current_scissor.x &&
               rect.y == m_current_scissor.y &&
               rect.width == m_current_scissor.width &&
               rect.height == m_current_scissor.height;
    };

    // Keep legacy m_batches populated for test_rmlui.py compatibility
    if (!m_batches.empty() &&
        m_batches.back().texture_handle == texture &&
        same_scissor(m_batches.back().scissor_enabled, m_batches.back().scissor))
    {
        m_batches.back().num_indices += num_indices;
    } else {
        DrawBatch batch;
        batch.index_offset = base_index;
        batch.num_indices = num_indices;
        batch.texture_handle = texture;
        batch.scissor_enabled = m_scissor_enabled;
        batch.scissor = m_current_scissor;
        m_batches.push_back(batch);
    }

    // Emit or merge ordered DrawGeometry command (respecting clip_mask_enabled state)
    if (!m_commands.empty() &&
        m_commands.back().type == RenderCommandType::DrawGeometry &&
        m_commands.back().texture_handle == texture &&
        m_commands.back().clip_mask_enabled == m_clip_mask_enabled &&
        same_scissor(m_commands.back().scissor_enabled, m_commands.back().scissor))
    {
        m_commands.back().num_indices += num_indices;
    } else {
        RenderCommand cmd;
        cmd.type = RenderCommandType::DrawGeometry;
        cmd.index_offset = base_index;
        cmd.num_indices = num_indices;
        cmd.texture_handle = texture;
        cmd.scissor_enabled = m_scissor_enabled;
        cmd.scissor = m_current_scissor;
        cmd.clip_mask_enabled = m_clip_mask_enabled;
        m_commands.push_back(std::move(cmd));
    }
}

void BlenderRenderInterface::ReleaseGeometry(Rml::CompiledGeometryHandle geometry) {
    if (geometry) {
        delete reinterpret_cast<CompiledGeometryData*>(geometry);
    }
}

Rml::TextureHandle BlenderRenderInterface::LoadTexture(
    Rml::Vector2i& texture_dimensions,
    const Rml::String& source)
{
    if (source.empty()) {
        return 0;
    }

    // 1. Live in-memory virtual texture registered from Python
    auto it_mem = m_memory_textures.find(source);
    if (it_mem != m_memory_textures.end()) {
        const MemoryTextureData& mem = it_mem->second;
        uintptr_t handle = m_next_texture_handle++;
        m_source_to_handle[source] = handle;
        m_handle_to_source[handle] = source;
        m_handle_dimensions[handle] = Rml::Vector2i(mem.width, mem.height);
        m_linear_textures.insert(handle);

        PendingTexture tex;
        tex.handle = handle;
        tex.width = mem.width;
        tex.height = mem.height;
        tex.pixels = mem.pixels;
        tex.linear_filter = true;
        m_pending_textures.push_back(std::move(tex));

        texture_dimensions = Rml::Vector2i(mem.width, mem.height);
        return handle;
    }

    // 2. Unregistered blendcss:// (or legacy blgpu://) virtual URI placeholder (allows late register_image without permanent load failure)
    if (source.rfind("blendcss://", 0) == 0 || source.rfind("blgpu://", 0) == 0) {
        uintptr_t handle = m_next_texture_handle++;
        m_source_to_handle[source] = handle;
        m_handle_to_source[handle] = source;
        m_handle_dimensions[handle] = Rml::Vector2i(1, 1);
        m_linear_textures.insert(handle);

        PendingTexture tex;
        tex.handle = handle;
        tex.width = 1;
        tex.height = 1;
        tex.pixels = {0, 0, 0, 0};
        tex.linear_filter = true;
        m_pending_textures.push_back(std::move(tex));

        texture_dimensions = Rml::Vector2i(1, 1);
        return handle;
    }

    // 3. Disk raster image (PNG, JPG, BMP, TGA, GIF, etc.) via stb_image
    std::vector<uint8_t> file_bytes;
    {
        std::ifstream file(std::filesystem::u8path(source), std::ios::binary | std::ios::ate);
        if (file.is_open()) {
            const std::streamsize size = file.tellg();
            if (size > 0) {
                file.seekg(0, std::ios::beg);
                file_bytes.resize(static_cast<size_t>(size));
                if (!file.read(reinterpret_cast<char*>(file_bytes.data()), size)) {
                    file_bytes.clear();
                }
            }
        }
    }

    if (file_bytes.empty()) {
        if (Rml::FileInterface* fi = Rml::GetFileInterface()) {
            if (Rml::FileHandle fh = fi->Open(source)) {
                const size_t len = fi->Length(fh);
                if (len > 0) {
                    file_bytes.resize(len);
                    fi->Read(file_bytes.data(), len, fh);
                }
                fi->Close(fh);
            }
        }
    }

    if (file_bytes.empty()) {
        return 0;
    }

    int w = 0, h = 0, comp = 0;
    uint8_t* decoded = stbi_load_from_memory(
        file_bytes.data(),
        static_cast<int>(file_bytes.size()),
        &w,
        &h,
        &comp,
        4
    );
    if (!decoded || w <= 0 || h <= 0) {
        if (decoded) stbi_image_free(decoded);
        return 0;
    }

    const size_t byte_count = static_cast<size_t>(w) * static_cast<size_t>(h) * 4;
    std::vector<uint8_t> pixels(decoded, decoded + byte_count);
    stbi_image_free(decoded);
    PremultiplyRGBA(pixels);

    uintptr_t handle = m_next_texture_handle++;
    m_source_to_handle[source] = handle;
    m_handle_to_source[handle] = source;
    m_handle_dimensions[handle] = Rml::Vector2i(w, h);
    m_linear_textures.insert(handle);

    PendingTexture tex;
    tex.handle = handle;
    tex.width = w;
    tex.height = h;
    tex.pixels = std::move(pixels);
    tex.linear_filter = true;
    m_pending_textures.push_back(std::move(tex));

    texture_dimensions = Rml::Vector2i(w, h);
    return handle;
}

Rml::TextureHandle BlenderRenderInterface::GenerateTexture(
    Rml::Span<const Rml::byte> source,
    Rml::Vector2i source_dimensions)
{
    if (source.empty() || source_dimensions.x <= 0 || source_dimensions.y <= 0) {
        return 0;
    }

    uintptr_t handle = m_next_texture_handle++;

    PendingTexture tex;
    tex.handle = handle;
    tex.width = source_dimensions.x;
    tex.height = source_dimensions.y;
    tex.pixels.resize(source.size());
    std::memcpy(tex.pixels.data(), source.data(), source.size());
    tex.linear_filter = false;

    m_pending_textures.push_back(std::move(tex));
    return handle;
}

void BlenderRenderInterface::ReleaseTexture(Rml::TextureHandle texture) {
    if (texture != 0) {
        m_released_textures.push_back(texture);
        m_linear_textures.erase(texture);
        m_handle_dimensions.erase(texture);
        auto it_src = m_handle_to_source.find(texture);
        if (it_src != m_handle_to_source.end()) {
            auto it_h = m_source_to_handle.find(it_src->second);
            if (it_h != m_source_to_handle.end() && it_h->second == texture) {
                m_source_to_handle.erase(it_h);
            }
            m_handle_to_source.erase(it_src);
        }
    }
}

bool BlenderRenderInterface::RegisterMemoryTexture(
    const std::string& name,
    int width,
    int height,
    const uint8_t* rgba_data,
    size_t byte_size,
    bool premultiply)
{
    if (name.empty() || width <= 0 || height <= 0 || !rgba_data) {
        return false;
    }
    const size_t expected_bytes = static_cast<size_t>(width) * static_cast<size_t>(height) * 4;
    if (byte_size < expected_bytes) {
        return false;
    }

    MemoryTextureData data;
    data.width = width;
    data.height = height;
    data.pixels.assign(rgba_data, rgba_data + expected_bytes);
    if (premultiply) {
        PremultiplyRGBA(data.pixels);
    }

    m_memory_textures[name] = std::move(data);
    const MemoryTextureData& stored = m_memory_textures[name];

    auto it_h = m_source_to_handle.find(name);
    if (it_h != m_source_to_handle.end()) {
        const uintptr_t handle = it_h->second;
        const auto it_dim = m_handle_dimensions.find(handle);
        if (it_dim != m_handle_dimensions.end() && it_dim->second.x == width && it_dim->second.y == height) {
            // Same size: update existing GPU texture handle in-place
            PendingTexture tex;
            tex.handle = handle;
            tex.width = width;
            tex.height = height;
            tex.pixels = stored.pixels;
            tex.linear_filter = true;
            m_pending_textures.push_back(std::move(tex));
        } else {
            // Dimensions changed (e.g., 1x1 placeholder -> real image): force RmlUi reload
            Rml::ReleaseTexture(name);
        }
    }
    return true;
}

void BlenderRenderInterface::UnregisterMemoryTexture(const std::string& name) {
    if (name.empty()) return;
    m_memory_textures.erase(name);
    Rml::ReleaseTexture(name);
}

void BlenderRenderInterface::ClearMemoryTextures() {
    m_memory_textures.clear();
    m_source_to_handle.clear();
    m_handle_to_source.clear();
    m_handle_dimensions.clear();
    m_linear_textures.clear();
}

void BlenderRenderInterface::EnableScissorRegion(bool enable) {
    m_scissor_enabled = enable;
}

void BlenderRenderInterface::SetScissorRegion(Rml::Rectanglei region) {
    m_current_scissor.x = region.Left();
    m_current_scissor.y = region.Top();
    m_current_scissor.width = region.Width();
    m_current_scissor.height = region.Height();
}

void BlenderRenderInterface::EnableClipMask(bool enable) {
    m_clip_mask_enabled = enable;
    RenderCommand cmd;
    cmd.type = RenderCommandType::EnableClipMask;
    cmd.clip_mask_enabled = enable;
    m_commands.push_back(std::move(cmd));
}

void BlenderRenderInterface::RenderToClipMask(
    Rml::ClipMaskOperation operation,
    Rml::CompiledGeometryHandle geometry,
    Rml::Vector2f translation)
{
    if (!geometry) return;
    auto* geom = reinterpret_cast<CompiledGeometryData*>(geometry);
    if (geom->vertices.empty() || geom->indices.empty()) return;

    uint32_t idx_offset = 0;
    uint32_t num_indices = 0;
    AppendGeometry(geom, translation, false, idx_offset, num_indices);

    RenderCommand cmd;
    cmd.type = RenderCommandType::RenderToClipMask;
    cmd.index_offset = idx_offset;
    cmd.num_indices = num_indices;
    cmd.clip_op = static_cast<int>(operation);
    cmd.scissor_enabled = m_scissor_enabled;
    cmd.scissor = m_current_scissor;
    m_commands.push_back(std::move(cmd));
}

Rml::LayerHandle BlenderRenderInterface::PushLayer() {
    m_layer_stack_depth += 1;
    RenderCommand cmd;
    cmd.type = RenderCommandType::PushLayer;
    cmd.layer_id = m_layer_stack_depth;
    m_commands.push_back(std::move(cmd));
    return static_cast<Rml::LayerHandle>(m_layer_stack_depth);
}

void BlenderRenderInterface::PopLayer() {
    if (m_layer_stack_depth > 0) {
        m_layer_stack_depth -= 1;
    }
    RenderCommand cmd;
    cmd.type = RenderCommandType::PopLayer;
    cmd.layer_id = m_layer_stack_depth;
    m_commands.push_back(std::move(cmd));
}

void BlenderRenderInterface::CompositeLayers(
    Rml::LayerHandle source,
    Rml::LayerHandle destination,
    Rml::BlendMode blend_mode,
    Rml::Span<const Rml::CompiledFilterHandle> filters)
{
    RenderCommand cmd;
    cmd.type = RenderCommandType::CompositeLayers;
    cmd.src_layer = static_cast<int>(source);
    cmd.dst_layer = static_cast<int>(destination);
    cmd.blend_mode = (blend_mode == Rml::BlendMode::Replace ? 1 : 0);
    cmd.scissor_enabled = m_scissor_enabled;
    cmd.scissor = m_current_scissor;
    cmd.clip_mask_enabled = m_clip_mask_enabled;

    cmd.filters.reserve(filters.size());
    for (Rml::CompiledFilterHandle fh : filters) {
        if (fh) {
            cmd.filters.push_back(*reinterpret_cast<const FilterData*>(fh));
        }
    }
    m_commands.push_back(std::move(cmd));
}

Rml::TextureHandle BlenderRenderInterface::SaveLayerAsTexture() {
    uintptr_t handle = m_next_texture_handle++;
    m_linear_textures.insert(handle);

    RenderCommand cmd;
    cmd.type = RenderCommandType::SaveLayerAsTexture;
    cmd.texture_handle = handle;
    cmd.layer_id = m_layer_stack_depth;
    cmd.scissor_enabled = m_scissor_enabled;
    cmd.scissor = m_current_scissor;
    m_commands.push_back(std::move(cmd));
    return handle;
}

Rml::CompiledFilterHandle BlenderRenderInterface::SaveLayerAsMaskImage() {
    RenderCommand cmd;
    cmd.type = RenderCommandType::SaveLayerAsMaskImage;
    cmd.layer_id = m_layer_stack_depth;
    cmd.scissor_enabled = m_scissor_enabled;
    cmd.scissor = m_current_scissor;
    m_commands.push_back(std::move(cmd));

    auto* filter = new FilterData();
    filter->type = CompiledFilterType::MaskImage;
    return reinterpret_cast<Rml::CompiledFilterHandle>(filter);
}

static void SetRowMajorMatrix(
    float (&dst)[16],
    float m00, float m01, float m02, float m03,
    float m10, float m11, float m12, float m13,
    float m20, float m21, float m22, float m23,
    float m30, float m31, float m32, float m33)
{
    dst[0] = m00;  dst[1] = m01;  dst[2] = m02;  dst[3] = m03;
    dst[4] = m10;  dst[5] = m11;  dst[6] = m12;  dst[7] = m13;
    dst[8] = m20;  dst[9] = m21;  dst[10] = m22; dst[11] = m23;
    dst[12] = m30; dst[13] = m31; dst[14] = m32; dst[15] = m33;
}

Rml::CompiledFilterHandle BlenderRenderInterface::CompileFilter(
    const Rml::String& name,
    const Rml::Dictionary& parameters)
{
    FilterData filter;

    if (name == "opacity") {
        filter.type = CompiledFilterType::Opacity;
        filter.value = Rml::Get(parameters, "value", 1.0f);
    } else if (name == "blur") {
        filter.type = CompiledFilterType::Blur;
        filter.value = Rml::Get(parameters, "sigma", 1.0f);
    } else if (name == "drop-shadow") {
        filter.type = CompiledFilterType::DropShadow;
        filter.value = Rml::Get(parameters, "sigma", 0.0f);
        const Rml::ColourbPremultiplied c = Rml::Get(parameters, "color", Rml::Colourb()).ToPremultiplied();
        filter.color[0] = (1.0f / 255.0f) * float(c[0]);
        filter.color[1] = (1.0f / 255.0f) * float(c[1]);
        filter.color[2] = (1.0f / 255.0f) * float(c[2]);
        filter.color[3] = (1.0f / 255.0f) * float(c[3]);
        const Rml::Vector2f offset = Rml::Get(parameters, "offset", Rml::Vector2f(0.0f));
        filter.offset_x = offset.x;
        filter.offset_y = offset.y;
    } else if (name == "brightness") {
        filter.type = CompiledFilterType::ColorMatrix;
        const float v = Rml::Get(parameters, "value", 1.0f);
        SetRowMajorMatrix(filter.color_matrix,
            v, 0, 0, 0,
            0, v, 0, 0,
            0, 0, v, 0,
            0, 0, 0, 1);
    } else if (name == "contrast") {
        filter.type = CompiledFilterType::ColorMatrix;
        const float v = Rml::Get(parameters, "value", 1.0f);
        const float g = 0.5f - 0.5f * v;
        SetRowMajorMatrix(filter.color_matrix,
            v, 0, 0, g,
            0, v, 0, g,
            0, 0, v, g,
            0, 0, 0, 1);
    } else if (name == "invert") {
        filter.type = CompiledFilterType::ColorMatrix;
        const float v = Rml::Math::Clamp(Rml::Get(parameters, "value", 1.0f), 0.0f, 1.0f);
        const float inv = 1.0f - 2.0f * v;
        SetRowMajorMatrix(filter.color_matrix,
            inv, 0,   0,   v,
            0,   inv, 0,   v,
            0,   0,   inv, v,
            0,   0,   0,   1);
    } else if (name == "grayscale") {
        filter.type = CompiledFilterType::ColorMatrix;
        const float v = Rml::Get(parameters, "value", 1.0f);
        const float rev = 1.0f - v;
        const float gx = v * 0.2126f;
        const float gy = v * 0.7152f;
        const float gz = v * 0.0722f;
        SetRowMajorMatrix(filter.color_matrix,
            gx + rev, gy,       gz,       0,
            gx,       gy + rev, gz,       0,
            gx,       gy,       gz + rev, 0,
            0,        0,        0,        1);
    } else if (name == "sepia") {
        filter.type = CompiledFilterType::ColorMatrix;
        const float v = Rml::Get(parameters, "value", 1.0f);
        const float rev = 1.0f - v;
        SetRowMajorMatrix(filter.color_matrix,
            v * 0.393f + rev, v * 0.769f,       v * 0.189f,       0,
            v * 0.349f,       v * 0.686f + rev, v * 0.168f,       0,
            v * 0.272f,       v * 0.534f,       v * 0.131f + rev, 0,
            0,                0,                0,                1);
    } else if (name == "hue-rotate") {
        filter.type = CompiledFilterType::ColorMatrix;
        const float v = Rml::Get(parameters, "value", 1.0f);
        const float s = Rml::Math::Sin(v);
        const float c = Rml::Math::Cos(v);
        SetRowMajorMatrix(filter.color_matrix,
            0.213f + 0.787f * c - 0.213f * s, 0.715f - 0.715f * c - 0.715f * s, 0.072f - 0.072f * c + 0.928f * s, 0,
            0.213f - 0.213f * c + 0.143f * s, 0.715f + 0.285f * c + 0.140f * s, 0.072f - 0.072f * c - 0.283f * s, 0,
            0.213f - 0.213f * c - 0.787f * s, 0.715f - 0.715f * c + 0.715f * s, 0.072f + 0.928f * c + 0.072f * s, 0,
            0,                                0,                                0,                                1);
    } else if (name == "saturate") {
        filter.type = CompiledFilterType::ColorMatrix;
        const float v = Rml::Get(parameters, "value", 1.0f);
        SetRowMajorMatrix(filter.color_matrix,
            0.213f + 0.787f * v, 0.715f - 0.715f * v, 0.072f - 0.072f * v, 0,
            0.213f - 0.213f * v, 0.715f + 0.285f * v, 0.072f - 0.072f * v, 0,
            0.213f - 0.213f * v, 0.715f - 0.715f * v, 0.072f + 0.928f * v, 0,
            0,                   0,                   0,                   1);
    }

    if (filter.type != CompiledFilterType::Invalid) {
        return reinterpret_cast<Rml::CompiledFilterHandle>(new FilterData(std::move(filter)));
    }
    Rml::Log::Message(Rml::Log::LT_WARNING, "Unsupported filter type '%s'.", name.c_str());
    return {};
}

void BlenderRenderInterface::ReleaseFilter(Rml::CompiledFilterHandle filter) {
    delete reinterpret_cast<FilterData*>(filter);
}

static void ApplyColorStops(ShaderData& shader, const Rml::Dictionary& parameters) {
    auto it = parameters.find("color_stop_list");
    if (it == parameters.end() || it->second.GetType() != Rml::Variant::COLORSTOPLIST) {
        return;
    }
    const Rml::ColorStopList& stops = it->second.GetReference<Rml::ColorStopList>();
    const int num_stops = Rml::Math::Min(static_cast<int>(stops.size()), 16);
    shader.stop_positions.resize(num_stops);
    shader.stop_colors.resize(static_cast<size_t>(num_stops) * 4);
    for (int i = 0; i < num_stops; ++i) {
        const Rml::ColorStop& stop = stops[i];
        shader.stop_positions[i] = stop.position.number;
        shader.stop_colors[i * 4 + 0] = (1.0f / 255.0f) * float(stop.color[0]);
        shader.stop_colors[i * 4 + 1] = (1.0f / 255.0f) * float(stop.color[1]);
        shader.stop_colors[i * 4 + 2] = (1.0f / 255.0f) * float(stop.color[2]);
        shader.stop_colors[i * 4 + 3] = (1.0f / 255.0f) * float(stop.color[3]);
    }
}

Rml::CompiledShaderHandle BlenderRenderInterface::CompileShader(
    const Rml::String& name,
    const Rml::Dictionary& parameters)
{
    ShaderData shader;

    if (name == "linear-gradient") {
        shader.type = CompiledShaderType::Gradient;
        const bool repeating = Rml::Get(parameters, "repeating", false);
        shader.gradient_func = (repeating ? GradientFunc::RepeatingLinear : GradientFunc::Linear);
        const Rml::Vector2f p0 = Rml::Get(parameters, "p0", Rml::Vector2f(0.0f));
        const Rml::Vector2f p1 = Rml::Get(parameters, "p1", Rml::Vector2f(0.0f));
        shader.px = p0.x;
        shader.py = p0.y;
        shader.vx = p1.x - p0.x;
        shader.vy = p1.y - p0.y;
        ApplyColorStops(shader, parameters);
    } else if (name == "radial-gradient") {
        shader.type = CompiledShaderType::Gradient;
        const bool repeating = Rml::Get(parameters, "repeating", false);
        shader.gradient_func = (repeating ? GradientFunc::RepeatingRadial : GradientFunc::Radial);
        const Rml::Vector2f center = Rml::Get(parameters, "center", Rml::Vector2f(0.0f));
        const Rml::Vector2f radius = Rml::Get(parameters, "radius", Rml::Vector2f(1.0f));
        shader.px = center.x;
        shader.py = center.y;
        shader.vx = (radius.x != 0.0f) ? (1.0f / radius.x) : 0.0f;
        shader.vy = (radius.y != 0.0f) ? (1.0f / radius.y) : 0.0f;
        ApplyColorStops(shader, parameters);
    } else if (name == "conic-gradient") {
        shader.type = CompiledShaderType::Gradient;
        const bool repeating = Rml::Get(parameters, "repeating", false);
        shader.gradient_func = (repeating ? GradientFunc::RepeatingConic : GradientFunc::Conic);
        const Rml::Vector2f center = Rml::Get(parameters, "center", Rml::Vector2f(0.0f));
        const float angle = Rml::Get(parameters, "angle", 0.0f);
        shader.px = center.x;
        shader.py = center.y;
        shader.vx = Rml::Math::Cos(angle);
        shader.vy = Rml::Math::Sin(angle);
        ApplyColorStops(shader, parameters);
    } else if (name == "shader") {
        const Rml::String value = Rml::Get(parameters, "value", Rml::String());
        if (value == "creation") {
            shader.type = CompiledShaderType::Creation;
            const Rml::Vector2f dims = Rml::Get(parameters, "dimensions", Rml::Vector2f(0.0f));
            shader.dim_x = dims.x;
            shader.dim_y = dims.y;
        }
    }

    if (shader.type != CompiledShaderType::Invalid) {
        return reinterpret_cast<Rml::CompiledShaderHandle>(new ShaderData(std::move(shader)));
    }
    Rml::Log::Message(Rml::Log::LT_WARNING, "Unsupported shader type '%s'.", name.c_str());
    return {};
}

void BlenderRenderInterface::RenderShader(
    Rml::CompiledShaderHandle shader_handle,
    Rml::CompiledGeometryHandle geometry_handle,
    Rml::Vector2f translation,
    Rml::TextureHandle /*texture*/)
{
    if (!shader_handle || !geometry_handle) return;
    const auto* geom = reinterpret_cast<const CompiledGeometryData*>(geometry_handle);
    if (geom->vertices.empty() || geom->indices.empty()) return;

    uint32_t idx_offset = 0;
    uint32_t num_indices = 0;
    AppendGeometry(geom, translation, false, idx_offset, num_indices);

    RenderCommand cmd;
    cmd.type = RenderCommandType::DrawShader;
    cmd.index_offset = idx_offset;
    cmd.num_indices = num_indices;
    cmd.scissor_enabled = m_scissor_enabled;
    cmd.scissor = m_current_scissor;
    cmd.clip_mask_enabled = m_clip_mask_enabled;
    cmd.shader = *reinterpret_cast<const ShaderData*>(shader_handle);
    if (cmd.shader.type == CompiledShaderType::Creation) {
        if (auto* sys = Rml::GetSystemInterface()) {
            cmd.shader.elapsed_time = static_cast<float>(sys->GetElapsedTime());
        }
    }
    m_commands.push_back(std::move(cmd));
}

void BlenderRenderInterface::ReleaseShader(Rml::CompiledShaderHandle shader_handle) {
    delete reinterpret_cast<ShaderData*>(shader_handle);
}

static inline uint64_t HashBytes(uint64_t h, const void* ptr, size_t size) {
    const uint8_t* p = static_cast<const uint8_t*>(ptr);
    for (size_t i = 0; i < size; ++i) {
        h ^= p[i];
        h *= 1099511628211ULL;
    }
    return h;
}

template <typename T>
static inline uint64_t HashVal(uint64_t h, const T& v) {
    return HashBytes(h, &v, sizeof(T));
}

uint64_t BlenderRenderInterface::GetFrameHash() const {
    uint64_t h = 14695981039346656037ULL;
    if (!m_vertices.empty()) {
        h = HashBytes(h, m_vertices.data(), m_vertices.size() * sizeof(GpuVertex));
    }
    if (!m_indices.empty()) {
        h = HashBytes(h, m_indices.data(), m_indices.size() * sizeof(uint32_t));
    }
    for (const auto& cmd : m_commands) {
        const int type_i = static_cast<int>(cmd.type);
        h = HashVal(h, type_i);
        h = HashVal(h, cmd.index_offset);
        h = HashVal(h, cmd.num_indices);
        h = HashVal(h, cmd.texture_handle);
        h = HashVal(h, cmd.scissor_enabled);
        h = HashVal(h, cmd.scissor.x);
        h = HashVal(h, cmd.scissor.y);
        h = HashVal(h, cmd.scissor.width);
        h = HashVal(h, cmd.scissor.height);
        h = HashVal(h, cmd.clip_mask_enabled);
        h = HashVal(h, cmd.clip_op);
        h = HashVal(h, cmd.layer_id);
        h = HashVal(h, cmd.src_layer);
        h = HashVal(h, cmd.dst_layer);
        h = HashVal(h, cmd.blend_mode);
        if (cmd.type == RenderCommandType::DrawShader) {
            const int st = static_cast<int>(cmd.shader.type);
            const int gf = static_cast<int>(cmd.shader.gradient_func);
            h = HashVal(h, st);
            h = HashVal(h, gf);
            h = HashVal(h, cmd.shader.px);
            h = HashVal(h, cmd.shader.py);
            h = HashVal(h, cmd.shader.vx);
            h = HashVal(h, cmd.shader.vy);
            h = HashVal(h, cmd.shader.dim_x);
            h = HashVal(h, cmd.shader.dim_y);
            h = HashVal(h, cmd.shader.elapsed_time);
            if (!cmd.shader.stop_positions.empty()) {
                h = HashBytes(h, cmd.shader.stop_positions.data(), cmd.shader.stop_positions.size() * sizeof(float));
            }
            if (!cmd.shader.stop_colors.empty()) {
                h = HashBytes(h, cmd.shader.stop_colors.data(), cmd.shader.stop_colors.size() * sizeof(float));
            }
        }
        for (const auto& f : cmd.filters) {
            const int ft = static_cast<int>(f.type);
            h = HashVal(h, ft);
            h = HashVal(h, f.value);
            h = HashVal(h, f.offset_x);
            h = HashVal(h, f.offset_y);
            h = HashBytes(h, f.color, sizeof(f.color));
            h = HashBytes(h, f.color_matrix, sizeof(f.color_matrix));
        }
    }
    return h;
}

std::vector<PendingTexture> BlenderRenderInterface::ConsumePendingTextures() {
    std::vector<PendingTexture> result;
    result.swap(m_pending_textures);
    return result;
}

std::vector<uintptr_t> BlenderRenderInterface::ConsumeReleasedTextures() {
    std::vector<uintptr_t> result;
    result.swap(m_released_textures);
    return result;
}

} // namespace RmlBlender
