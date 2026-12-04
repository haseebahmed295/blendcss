#include "blender_system_interface.h"
#include <iostream>

namespace RmlBlender {

BlenderSystemInterface::BlenderSystemInterface() {
    m_start_time = std::chrono::high_resolution_clock::now();
}

BlenderSystemInterface::~BlenderSystemInterface() = default;

double BlenderSystemInterface::GetElapsedTime() {
    auto now = std::chrono::high_resolution_clock::now();
    std::chrono::duration<double> elapsed = now - m_start_time;
    return elapsed.count();
}

bool BlenderSystemInterface::LogMessage(Rml::Log::Type type, const Rml::String& message) {
    const char* prefix = "[RmlUi]";
    switch (type) {
        case Rml::Log::LT_ERROR:
            std::cerr << prefix << " [ERROR] " << message << std::endl;
            break;
        case Rml::Log::LT_WARNING:
            std::cout << prefix << " [WARNING] " << message << std::endl;
            break;
        case Rml::Log::LT_INFO:
        default:
            std::cout << prefix << " [INFO] " << message << std::endl;
            break;
    }
    return true;
}

void BlenderSystemInterface::SetMouseCursor(const Rml::String& cursor_name) {
    m_cursor_name = cursor_name;
}

} // namespace RmlBlender
