import 'package:flutter/material.dart';
import 'package:just_audio/just_audio.dart';
import 'dart:async';

class VoiceAnnouncementCallScreen extends StatefulWidget {
  final String announcementId;
  final String title;
  final String audioUrl;
  final String priority;
  final String? teacherName;

  const VoiceAnnouncementCallScreen({
    Key? key,
    required this.announcementId,
    required this.title,
    required this.audioUrl,
    required this.priority,
    this.teacherName,
  }) : super(key: key);

  @override
  State<VoiceAnnouncementCallScreen> createState() =>
      _VoiceAnnouncementCallScreenState();
}

class _VoiceAnnouncementCallScreenState
    extends State<VoiceAnnouncementCallScreen> with TickerProviderStateMixin {
  final AudioPlayer _audioPlayer = AudioPlayer();
  final AudioPlayer _ringtonePlayer = AudioPlayer(); // Ringtone player
  bool _isPlaying = false;
  bool _isLoading = false;
  bool _callAccepted = false; // NEW: Track if call is accepted
  Duration _duration = Duration.zero;
  Duration _position = Duration.zero;
  Timer? _timeoutTimer; // Timer for 15-second timeout
  int _remainingSeconds = 15; // Countdown timer

  late AnimationController _pulseController;
  late Animation<double> _pulseAnimation;
  late AnimationController _shakeController;
  late Animation<double> _shakeAnimation;

  @override
  void initState() {
    super.initState();

    print('🎯 Voice Call Screen initialized');
    print('📞 Audio URL: ${widget.audioUrl}');
    print('📞 Title: ${widget.title}');

    // Setup pulse animation for avatar
    _pulseController = AnimationController(
      duration: const Duration(milliseconds: 1500),
      vsync: this,
    )..repeat(reverse: true);

    _pulseAnimation = Tween<double>(begin: 1.0, end: 1.1).animate(
      CurvedAnimation(parent: _pulseController, curve: Curves.easeInOut),
    );

    // Setup shake animation for incoming call
    _shakeController = AnimationController(
      duration: const Duration(milliseconds: 500),
      vsync: this,
    )..repeat(reverse: true);

    _shakeAnimation = Tween<double>(begin: -5, end: 5).animate(
      CurvedAnimation(parent: _shakeController, curve: Curves.easeInOut),
    );

    _setupAudioListeners();

    // Start ringtone
    _playRingtone();

    // Start 15-second timeout timer
    _startTimeoutTimer();
  }

  // Play ringtone on loop during incoming call
  Future<void> _playRingtone() async {
    try {
      print('🔔 Starting ringtone...');
      // Use a free ringtone URL that loops
      const ringtoneUrl =
          'https://www.soundjay.com/phone/sounds/phone-calling-1.mp3';
      await _ringtonePlayer.setLoopMode(LoopMode.one);
      await _ringtonePlayer.setVolume(1.0);
      await _ringtonePlayer.setUrl(ringtoneUrl);
      await _ringtonePlayer.play();
      print('🔔 Ringtone playing from URL');
    } catch (e) {
      print('⚠️ Could not play ringtone: $e');
    }
  }

  // Start 15-second timeout countdown
  void _startTimeoutTimer() {
    print('⏰ Starting 15-second timeout timer');
    _timeoutTimer = Timer.periodic(const Duration(seconds: 1), (timer) {
      if (mounted) {
        setState(() {
          _remainingSeconds--;
        });

        if (_remainingSeconds <= 0) {
          print('⏰ Timeout reached - auto-rejecting call');
          timer.cancel();
          _rejectCall();
        }
      }
    });
  }

  void _setupAudioListeners() {
    // Listen to player state
    _audioPlayer.playerStateStream.listen((state) {
      if (mounted) {
        print('🎵 Audio player state: ${state.processingState}');
        setState(() {
          _isPlaying = state.playing;
        });
      }
    });

    // Listen to duration
    _audioPlayer.durationStream.listen((duration) {
      if (mounted && duration != null) {
        setState(() {
          _duration = duration;
        });
      }
    });

    // Listen to position
    _audioPlayer.positionStream.listen((position) {
      if (mounted) {
        setState(() {
          _position = position;
        });
      }
    });

    // Auto-complete when audio ends
    _audioPlayer.playerStateStream.listen((state) {
      if (mounted && state.processingState == ProcessingState.completed) {
        Navigator.of(context).pop();
      }
    });
  }

  // Accept call and start playing audio
  Future<void> _acceptCall() async {
    print('✅ Call accepted - starting audio playback');

    // Stop ringtone immediately
    await _ringtonePlayer.stop();
    print('🔔 Ringtone stopped');

    // Cancel timeout timer
    _timeoutTimer?.cancel();
    print('⏰ Timeout timer cancelled');

    setState(() {
      _callAccepted = true;
      _isLoading = true;
    });

    _shakeController.stop();

    try {
      print('🎵 Attempting to play audio from: ${widget.audioUrl}');
      await _audioPlayer.setUrl(widget.audioUrl);
      print('🎵 Audio source set successfully');

      await _audioPlayer.play();
      print('🎵 Audio playback started');

      setState(() {
        _isLoading = false;
      });
    } catch (e) {
      print('❌ Error playing audio: $e');
      setState(() {
        _isLoading = false;
      });
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Error playing audio: $e')),
        );
      }
    }
  }

  // Reject call and close screen
  void _rejectCall() {
    print('❌ Call rejected');
    _timeoutTimer?.cancel();
    _ringtonePlayer.stop();
    _audioPlayer.stop();
    Navigator.of(context).pop();
  }

  @override
  void dispose() {
    _timeoutTimer?.cancel();
    _ringtonePlayer.dispose();
    _audioPlayer.dispose();
    _pulseController.dispose();
    _shakeController.dispose();
    super.dispose();
  }

  Future<void> _togglePlayPause() async {
    if (_isPlaying) {
      await _audioPlayer.pause();
    } else {
      await _audioPlayer.play();
    }
  }

  String _formatDuration(Duration duration) {
    String twoDigits(int n) => n.toString().padLeft(2, '0');
    final minutes = twoDigits(duration.inMinutes.remainder(60));
    final seconds = twoDigits(duration.inSeconds.remainder(60));
    return '$minutes:$seconds';
  }

  Color _getPriorityColor() {
    switch (widget.priority.toLowerCase()) {
      case 'urgent':
        return Colors.red;
      case 'high':
        return Colors.orange;
      case 'medium':
        return Colors.blue;
      default:
        return Colors.grey;
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.black87,
      body: SafeArea(
        child: _callAccepted ? _buildCallAcceptedUI() : _buildIncomingCallUI(),
      ),
    );
  }

  // Incoming call UI - shown first
  Widget _buildIncomingCallUI() {
    return Column(
      children: [
        // Header
        Padding(
          padding: const EdgeInsets.all(16.0),
          child: Row(
            children: [
              Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                decoration: BoxDecoration(
                  color: _getPriorityColor(),
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Text(
                  widget.priority.toUpperCase(),
                  style: const TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.bold,
                    fontSize: 12,
                  ),
                ),
              ),
              const Spacer(),
              const Text(
                'School Announcement',
                style: TextStyle(
                  color: Colors.white70,
                  fontSize: 14,
                ),
              ),
            ],
          ),
        ),

        const Spacer(),

        // Ringing icon with shake animation
        AnimatedBuilder(
          animation: _shakeAnimation,
          builder: (context, child) {
            return Transform.translate(
              offset: Offset(_shakeAnimation.value, 0),
              child: child,
            );
          },
          child: Container(
            width: 180,
            height: 180,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              gradient: LinearGradient(
                colors: [
                  _getPriorityColor().withOpacity(0.3),
                  _getPriorityColor().withOpacity(0.1),
                ],
              ),
              boxShadow: [
                BoxShadow(
                  color: _getPriorityColor().withOpacity(0.5),
                  blurRadius: 40,
                  spreadRadius: 10,
                ),
              ],
            ),
            child: const Icon(
              Icons.campaign,
              size: 80,
              color: Colors.white,
            ),
          ),
        ),

        const SizedBox(height: 40),

        // Title
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 32.0),
          child: Text(
            widget.title,
            textAlign: TextAlign.center,
            style: const TextStyle(
              color: Colors.white,
              fontSize: 24,
              fontWeight: FontWeight.bold,
            ),
          ),
        ),

        const SizedBox(height: 8),

        // Subtitle
        const Text(
          'Incoming Voice Announcement',
          style: TextStyle(
            color: Colors.white70,
            fontSize: 16,
          ),
        ),

        const SizedBox(height: 20),

        // Countdown timer
        Text(
          'Ringing... $_remainingSeconds s',
          style: const TextStyle(
            color: Colors.white60,
            fontSize: 14,
          ),
        ),

        const Spacer(),

        // Accept/Reject buttons
        Padding(
          padding: const EdgeInsets.all(32.0),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.spaceEvenly,
            children: [
              // Reject button
              Column(
                children: [
                  Container(
                    width: 70,
                    height: 70,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: Colors.red,
                      boxShadow: [
                        BoxShadow(
                          color: Colors.red.withOpacity(0.3),
                          blurRadius: 20,
                          spreadRadius: 5,
                        ),
                      ],
                    ),
                    child: IconButton(
                      icon: const Icon(Icons.call_end, size: 35),
                      color: Colors.white,
                      onPressed: _rejectCall,
                    ),
                  ),
                  const SizedBox(height: 8),
                  const Text(
                    'Decline',
                    style: TextStyle(color: Colors.white70, fontSize: 14),
                  ),
                ],
              ),

              // Accept button
              Column(
                children: [
                  Container(
                    width: 70,
                    height: 70,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: Colors.green,
                      boxShadow: [
                        BoxShadow(
                          color: Colors.green.withOpacity(0.3),
                          blurRadius: 20,
                          spreadRadius: 5,
                        ),
                      ],
                    ),
                    child: IconButton(
                      icon: const Icon(Icons.call, size: 35),
                      color: Colors.white,
                      onPressed: _acceptCall,
                    ),
                  ),
                  const SizedBox(height: 8),
                  const Text(
                    'Accept',
                    style: TextStyle(color: Colors.white70, fontSize: 14),
                  ),
                ],
              ),
            ],
          ),
        ),

        const SizedBox(height: 40),
      ],
    );
  }

  // Call accepted UI - shown after accepting
  Widget _buildCallAcceptedUI() {
    return Column(
      children: [
        // Header
        Padding(
          padding: const EdgeInsets.all(16.0),
          child: Row(
            children: [
              Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                decoration: BoxDecoration(
                  color: _getPriorityColor(),
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Text(
                  widget.priority.toUpperCase(),
                  style: const TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.bold,
                    fontSize: 12,
                  ),
                ),
              ),
              const Spacer(),
              const Text(
                'Playing...',
                style: TextStyle(
                  color: Colors.white70,
                  fontSize: 14,
                ),
              ),
            ],
          ),
        ),

        const Spacer(),

        // Animated Avatar
        ScaleTransition(
          scale:
              _isPlaying ? _pulseAnimation : const AlwaysStoppedAnimation(1.0),
          child: Container(
            width: 180,
            height: 180,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              gradient: LinearGradient(
                colors: [
                  _getPriorityColor().withOpacity(0.3),
                  _getPriorityColor().withOpacity(0.1),
                ],
              ),
              boxShadow: [
                BoxShadow(
                  color: _getPriorityColor().withOpacity(0.5),
                  blurRadius: 40,
                  spreadRadius: 10,
                ),
              ],
            ),
            child: Icon(
              _isPlaying ? Icons.campaign : Icons.pause_circle_outline,
              size: 80,
              color: Colors.white,
            ),
          ),
        ),

        const SizedBox(height: 40),

        // Title
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 32.0),
          child: Text(
            widget.title,
            textAlign: TextAlign.center,
            style: const TextStyle(
              color: Colors.white,
              fontSize: 24,
              fontWeight: FontWeight.bold,
            ),
          ),
        ),

        const SizedBox(height: 8),

        // Subtitle
        Text(
          widget.teacherName ?? 'Voice Announcement',
          style: const TextStyle(
            color: Colors.white70,
            fontSize: 16,
          ),
        ),

        const Spacer(),

        // Loading indicator or progress bar
        if (_isLoading)
          const Padding(
            padding: EdgeInsets.symmetric(horizontal: 32.0),
            child: LinearProgressIndicator(
              backgroundColor: Colors.white24,
              valueColor: AlwaysStoppedAnimation<Color>(Colors.white),
            ),
          )
        else
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 32.0),
            child: Column(
              children: [
                // Progress bar
                SliderTheme(
                  data: SliderTheme.of(context).copyWith(
                    trackHeight: 2.0,
                    thumbShape:
                        const RoundSliderThumbShape(enabledThumbRadius: 6.0),
                    overlayShape:
                        const RoundSliderOverlayShape(overlayRadius: 14.0),
                  ),
                  child: Slider(
                    value: _position.inSeconds.toDouble(),
                    max: _duration.inSeconds.toDouble(),
                    activeColor: Colors.white,
                    inactiveColor: Colors.white24,
                    onChanged: (value) async {
                      await _audioPlayer.seek(Duration(seconds: value.toInt()));
                    },
                  ),
                ),

                // Time labels
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 16.0),
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(
                        _formatDuration(_position),
                        style: const TextStyle(
                            color: Colors.white70, fontSize: 12),
                      ),
                      Text(
                        _formatDuration(_duration),
                        style: const TextStyle(
                            color: Colors.white70, fontSize: 12),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),

        const SizedBox(height: 40),

        // Control buttons
        Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            // Play/Pause button
            Container(
              width: 70,
              height: 70,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: Colors.white,
                boxShadow: [
                  BoxShadow(
                    color: Colors.white.withOpacity(0.3),
                    blurRadius: 20,
                    spreadRadius: 5,
                  ),
                ],
              ),
              child: IconButton(
                icon: Icon(
                  _isPlaying ? Icons.pause : Icons.play_arrow,
                  size: 40,
                ),
                color: Colors.black87,
                onPressed: _isLoading ? null : _togglePlayPause,
              ),
            ),
          ],
        ),

        const SizedBox(height: 60),

        // End Call button
        TextButton.icon(
          onPressed: _rejectCall,
          icon: const Icon(Icons.call_end, color: Colors.red),
          label: const Text(
            'End Call',
            style: TextStyle(
              color: Colors.red,
              fontSize: 16,
            ),
          ),
        ),

        const SizedBox(height: 20),
      ],
    );
  }
}
