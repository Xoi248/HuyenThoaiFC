class_name CoordinateConverter
extends RefCounted
## Coordinate conversions for the Character Factory (Module 03).
##
## Source Image Space : origin top-left of the source image, +X right, +Y down, source pixels.
## Character Local    : origin = character_origin (between the feet, on the ground line), +X right, +Y down.
##                      The body lives at negative Y. character = source - origin.
## Texture Space      : origin top-left of a part texture. source = texture + source_offset.
##
## All values are float (Vector2); nothing is rounded here. Texture size is only needed to test whether a
## point lies inside a texture; it never changes the mapping.


static func source_to_character(p: Vector2, origin: Vector2) -> Vector2:
	return p - origin


static func character_to_source(p: Vector2, origin: Vector2) -> Vector2:
	return p + origin


static func texture_to_source(p: Vector2, source_offset: Vector2) -> Vector2:
	return p + source_offset


static func source_to_texture(p: Vector2, source_offset: Vector2) -> Vector2:
	return p - source_offset


static func texture_to_character(p: Vector2, source_offset: Vector2, origin: Vector2) -> Vector2:
	return source_to_character(texture_to_source(p, source_offset), origin)


static func character_to_texture(p: Vector2, source_offset: Vector2, origin: Vector2) -> Vector2:
	return source_to_texture(character_to_source(p, origin), source_offset)


static func texture_rect_in_character(source_offset: Vector2, texture_size: Vector2, origin: Vector2) -> Rect2:
	return Rect2(texture_to_character(Vector2.ZERO, source_offset, origin), texture_size)


static func is_inside_texture(p_texture: Vector2, texture_size: Vector2) -> bool:
	return p_texture.x >= 0.0 and p_texture.y >= 0.0 and p_texture.x < texture_size.x and p_texture.y < texture_size.y
