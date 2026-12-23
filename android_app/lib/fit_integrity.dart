/// Guard the exact 14-byte-header FIT contract produced by this server.
/// CRC is not a signature; HTTPS and authenticated ownership remain required.
int fitCrc(Iterable<int> bytes){
  int crc=0;
  for(final value in bytes){
    crc^=value;
    for(int i=0;i<8;i++){crc=(crc>>1)^((crc&1)!=0?0xa001:0);}
  }
  return crc;
}
bool validWorkoutFit(List<int> bytes){
  if(bytes.length<17||bytes.length>1048576||bytes[0]!=14||
      bytes[8]!=46||bytes[9]!=70||bytes[10]!=73||bytes[11]!=84)return false;
  final size=bytes[4]|(bytes[5]<<8)|(bytes[6]<<16)|(bytes[7]<<24);
  if(size<=0||size+16!=bytes.length)return false;
  int le16(int i)=>bytes[i]|(bytes[i+1]<<8);
  return fitCrc(bytes.take(12))==le16(12)&&fitCrc(bytes.take(bytes.length-2))==le16(bytes.length-2);
}
