#pragma once

#include <RmlUi/Core/RenderInterface.h>
#include <RmlUi/Core/Types.h>
#include <RmlUi/Core/Span.h>
#include <vector>
#include <unordered_map>
#include <unordered_set>
#include <cstdint>
#include <string>

namespace RmlBlender {

#pragma pack(push, 1)
struct GpuVertex {
    float x, y;
    float u, v;
    uint8_t r, g, b, a;
};
#pragma pack(pop)

struct ScissorRect {
    int x;
    int y;
    int width;
    int height;
};

struct DrawBatch {
    uint32_t index_offset;
    uint32_t num_indices;
    uintptr_t texture_handle; // 0 if untextured
    bool scissor_enabled;
    ScissorRect scissor;
};

enum class GradientFunc : int {
    Linear = 0,
    Radial = 1,
    Conic = 2,
    RepeatingLinear = 3,
    RepeatingRadial = 4,
    RepeatingConic = 5,
};

enum class CompiledShaderType : int {
    Invalid = 0,
    Gradient = 1,
    Creation = 2,
};

enum class CompiledFilterType : int {
    Invalid = 0,
    Opacity = 1,
    Blur = 2,
    DropShadow = 3,
    ColorMatrix = 4,
    MaskImage = 5,
};

enum class RenderCommandType : int {
    DrawGeometry = 0,
    DrawShader = 1,
    PushLayer = 2,
    PopLayer = 3,
    CompositeLayers = 4,
    SaveLayerAsTexture = 5,
    SaveLayerAsMaskImage = 6,
    EnableClipMask = 7,
    RenderToClipMask = 8,
};

struct ShaderData {
    CompiledShaderType type = CompiledShaderType::Invalid;
    GradientFunc gradient_func = GradientFunc::Linear;
    float px = 0.0f, py = 0.0f;
    float vx = 0.0f, vy = 0.0f;
    std::vector<float> stop_positions;
    std::vector<float> stop_colors; // 4 floats premultiplied RGBA per stop
    float dim_x = 0.0f, dim_y = 0.0f;
    float elapsed_time = 0.0f;
};

struct FilterData {
    CompiledFilterType type = CompiledFilterType::Invalid;
    float value = 1.0f; // opacity factor or blur sigma
    float offset_x = 0.0f, offset_y = 0.0f;
    float color[4] = {0.0f, 0.0f, 0.0f, 0.0f}; // premultiplied RGBA
    float color_matrix[16] = {                 // row-major 4x4
        1.0f, 0.0f, 0.0f, 0.0f,
        0.0f, 1.0f, 0.0f, 0.0f,
        0.0f, 0.0f, 1.0f, 0.0f,
        0.0f, 0.0f, 0.0f, 1.0f,
    };
};

struct RenderCommand {
    RenderCommandType type = RenderCommandType::DrawGeometry;
    uint32_t index_offset = 0;
    uint32_t num_indices = 0;
    uintptr_t texture_handle = 0;
    bool scissor_enabled = false;
    ScissorRect scissor{0, 0, 0, 0};
    bool clip_mask_enabled = false;
    int clip_op = 0; // 0=Set, 1=SetInverse, 2=Intersect
    int layer_id = 0;
    int src_layer = 0;
    int dst_layer = 0;
    int blend_mode = 0; // 0=Blend, 1=Replace
    ShaderData shader;
    std::vector<FilterData> filters;
};

struct PendingTexture {
    uintptr_t handle;
    int width;
    int height;
    std::vector<uint8_t> pixels; // RGBA8
    bool linear_filter = false;
};

struct MemoryTextureData {
    int width = 0;
    int height = 0;
    std::vector<uint8_t> pixels; // Premultiplied RGBA8
};

struct CompiledGeometryData {
    std::vector<GpuVertex> vertices;
    std::vector<uint32_t> indices;
};

class BlenderRenderInterface : public Rml::RenderInterface {
public:
    BlenderRenderInterface();
    ~BlenderRenderInterface() override;

    void BeginFrame();
    void EndFrame();

    // RmlUi 6.4 RenderInterface methods
    Rml::CompiledGeometryHandle CompileGeometry(Rml::Span<const Rml::Vertex> vertices,
                                                Rml::Span<const int> indices) override;

    void RenderGeometry(Rml::CompiledGeometryHandle geometry,
                        Rml::Vector2f translation,
                        Rml::TextureHandle texture) override;

    void ReleaseGeometry(Rml::CompiledGeometryHandle geometry) override;

    Rml::TextureHandle LoadTexture(Rml::Vector2i& texture_dimensions,
                                   const Rml::String& source) override;

    Rml::TextureHandle GenerateTexture(Rml::Span<const Rml::byte> source,
                                       Rml::Vector2i source_dimensions) override;

    void ReleaseTexture(Rml::TextureHandle texture) override;

    void EnableScissorRegion(bool enable) override;
    void SetScissorRegion(Rml::Rectanglei region) override;

    void EnableClipMask(bool enable) override;
    void RenderToClipMask(Rml::ClipMaskOperation operation, Rml::CompiledGeometryHandle geometry,
                          Rml::Vector2f translation) override;

    Rml::LayerHandle PushLayer() override;
    void CompositeLayers(Rml::LayerHandle source, Rml::LayerHandle destination, Rml::BlendMode blend_mode,
                         Rml::Span<const Rml::CompiledFilterHandle> filters) override;
    void PopLayer() override;
    Rml::TextureHandle SaveLayerAsTexture() override;
    Rml::CompiledFilterHandle SaveLayerAsMaskImage() override;

    Rml::CompiledFilterHandle CompileFilter(const Rml::String& name, const Rml::Dictionary& parameters) override;
    void ReleaseFilter(Rml::CompiledFilterHandle filter) override;

    Rml::CompiledShaderHandle CompileShader(const Rml::String& name, const Rml::Dictionary& parameters) override;
    void RenderShader(Rml::CompiledShaderHandle shader, Rml::CompiledGeometryHandle geometry,
                      Rml::Vector2f translation, Rml::TextureHandle texture) override;
    void ReleaseShader(Rml::CompiledShaderHandle shader) override;

    // Buffer queries for Python
    const std::vector<GpuVertex>& GetVertices() const { return m_vertices; }
    const std::vector<uint32_t>& GetIndices() const { return m_indices; }
    const std::vector<DrawBatch>& GetBatches() const { return m_batches; }
    const std::vector<RenderCommand>& GetCommands() const { return m_commands; }
    uint64_t GetFrameHash() const;

    std::vector<PendingTexture> ConsumePendingTextures();
    std::vector<uintptr_t> ConsumeReleasedTextures();

    bool RegisterMemoryTexture(const std::string& name, int width, int height,
                               const uint8_t* rgba_data, size_t byte_size, bool premultiply);
    void UnregisterMemoryTexture(const std::string& name);
    void ClearMemoryTextures();

private:
    void AppendGeometry(const CompiledGeometryData* geom, Rml::Vector2f translation, bool snap_pixels,
                        uint32_t& out_index_offset, uint32_t& out_num_indices);

    std::vector<GpuVertex> m_vertices;
    std::vector<uint32_t> m_indices;
    std::vector<DrawBatch> m_batches;
    std::vector<RenderCommand> m_commands;

    bool m_scissor_enabled = false;
    ScissorRect m_current_scissor{0, 0, 0, 0};
    bool m_clip_mask_enabled = false;
    int m_layer_stack_depth = 0;

    uintptr_t m_next_texture_handle = 1;
    std::vector<PendingTexture> m_pending_textures;
    std::vector<uintptr_t> m_released_textures;

    std::unordered_map<std::string, MemoryTextureData> m_memory_textures;
    std::unordered_map<std::string, uintptr_t> m_source_to_handle;
    std::unordered_map<uintptr_t, std::string> m_handle_to_source;
    std::unordered_map<uintptr_t, Rml::Vector2i> m_handle_dimensions;
    std::unordered_set<uintptr_t> m_linear_textures;
};

} // namespace RmlBlender
