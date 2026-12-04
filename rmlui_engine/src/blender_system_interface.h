#pragma once

#include <RmlUi/Core/SystemInterface.h>
#include <chrono>
#include <string>

namespace RmlBlender {

class BlenderSystemInterface : public Rml::SystemInterface {
public:
    BlenderSystemInterface();
    virtual ~BlenderSystemInterface();

    double GetElapsedTime() override;
    bool LogMessage(Rml::Log::Type type, const Rml::String& message) override;
    void SetMouseCursor(const Rml::String& cursor_name) override;

    const std::string& GetMouseCursor() const { return m_cursor_name; }
    void ResetMouseCursor() { m_cursor_name.clear(); }

private:
    std::chrono::high_resolution_clock::time_point m_start_time;
    std::string m_cursor_name;
};

} // namespace RmlBlender
